const TOPIC_NUMBER = String(window.TOPIC_NUMBER || '').trim()
    || (window.location.pathname.match(/quiz_topic_(\d+)\.html/) || [])[1]
    || '';

let allQuestions = [];
let sessionQuestions = [];
let activeQuestions = [];
let round = 1;
let checked = false;
let wrongIds = new Set();
const RETRY_STORAGE_KEY = 'quiz_retry_payload';
const COMPLETED_TOPICS_KEY = 'quiz_completed_topics_v1';

function shuffleArray(items) {
    const result = [...items];
    for (let index = result.length - 1; index > 0; index--) {
        const swapIndex = Math.floor(Math.random() * (index + 1));
        [result[index], result[swapIndex]] = [result[swapIndex], result[index]];
    }
    return result;
}

function prepareQuestionsForSession(questions) {
    return questions.map(question => ({
        ...question,
        answers: Array.isArray(question.answers)
            ? shuffleArray(question.answers.map(answer => ({ ...answer })))
            : []
    }));
}

function markTopicCompleted() {
    if (!TOPIC_NUMBER) return;
    try {
        const raw = localStorage.getItem(COMPLETED_TOPICS_KEY);
        const completed = raw ? JSON.parse(raw) : [];
        const asString = String(TOPIC_NUMBER);
        if (!Array.isArray(completed)) {
            localStorage.setItem(COMPLETED_TOPICS_KEY, JSON.stringify([asString]));
            return;
        }
        if (!completed.includes(asString)) {
            completed.push(asString);
            localStorage.setItem(COMPLETED_TOPICS_KEY, JSON.stringify(completed));
        }
    } catch (e) {
        console.warn('Unable to save completed topic', e);
    }
}

async function loadQuizData() {
    if (!TOPIC_NUMBER) {
        throw new Error('Topic number is missing');
    }
    const response = await fetch(`data/topic_${TOPIC_NUMBER}.json`);
    if (!response.ok) {
        throw new Error(`Failed to load data/topic_${TOPIC_NUMBER}.json: HTTP ${response.status}`);
    }
    return response.json();
}

function showLoadError(message) {
    document.getElementById('topic-title').textContent = `Тема ${TOPIC_NUMBER || '?'}`;
    const container = document.getElementById('questions-container');
    container.innerHTML = `<div class="q-card"><div class="q-header"><div class="q-text">${message}</div></div></div>`;
    document.getElementById('btn-check').style.display = 'none';
    document.getElementById('btn-retry').style.display = 'none';
    document.getElementById('btn-reset').style.display = 'none';
}

async function initializeQuiz() {
    try {
        const quizData = await loadQuizData();

        allQuestions = Array.isArray(quizData.questions)
            ? prepareQuestionsForSession(quizData.questions)
            : [];
        const topicLabel = quizData.title || `Тема ${quizData.topic || TOPIC_NUMBER}`;
        document.getElementById('topic-title').textContent = topicLabel;

        sessionQuestions = [...allQuestions];
        activeQuestions = [...allQuestions];

        const urlParams = new URLSearchParams(window.location.search);
        const isRetryPage = urlParams.get('retry') === '1';
        if (isRetryPage) {
            try {
                const payloadRaw = sessionStorage.getItem(RETRY_STORAGE_KEY);
                if (payloadRaw) {
                    const payload = JSON.parse(payloadRaw);
                    if (Array.isArray(payload.questions) && payload.questions.length > 0) {
                        sessionQuestions = payload.questions;
                        activeQuestions = [...payload.questions];
                        round = payload.round || 2;
                    }
                } else {
                    window.history.replaceState({}, '', window.location.pathname);
                }
            } catch (e) {
                console.warn('Retry payload parse failed', e);
                window.history.replaceState({}, '', window.location.pathname);
            }
        }

        renderQuestions();
    } catch (error) {
        console.error(error);
        showLoadError('Грешка при зареждане на въпросите. Проверете дали JSON файлът съществува и отворете през локален сървър.');
    }
}

initializeQuiz();

function renderQuestions() {
    checked = false;
    const container = document.getElementById('questions-container');
    container.innerHTML = '';
    container.style.display = 'block';
    document.getElementById('summary').style.display = 'none';
    document.getElementById('completion').style.display = 'none';
    document.getElementById('btn-check').style.display = '';
    document.getElementById('btn-retry').style.display = 'none';
    document.getElementById('btn-reset').style.display = 'none';

    if (round > 1) {
        const banner = document.getElementById('round-banner');
        banner.textContent = `🔁 Кръг ${round} — ${activeQuestions.length} грешни въпроса за повторение`;
        banner.style.display = 'block';
    }

    activeQuestions.forEach((q, idx) => {
        const card = createQuestionCard(q, idx);
        container.appendChild(card);
    });

    updateStats();
}

function createQuestionCard(q, idx) {
    const card = document.createElement('div');
    card.className = 'q-card';
    card.dataset.idx = idx;

    const hdr = document.createElement('div');
    hdr.className = 'q-header';

    const badge = document.createElement('div');
    badge.className = 'q-badge';
    const correctCount = Array.isArray(q.answers)
        ? q.answers.filter(a => a.correct).length
        : 0;
    badge.innerHTML = `<span class="q-number">${q.number}</span><span class="q-pts">${q.points} т.</span><span class="q-correct-count">Верни: ${correctCount}</span>`;

    const qtxt = document.createElement('div');
    qtxt.className = 'q-text';
    qtxt.textContent = q.question;

    hdr.appendChild(badge);
    hdr.appendChild(qtxt);
    card.appendChild(hdr);

    if (q.image) {
        const img = document.createElement('img');
        img.className = 'q-image';
        img.src = q.image;
        img.alt = 'Изображение към въпрос';
        img.loading = 'lazy';
        card.appendChild(img);
    }

    if (q.video) {
        const wrap = document.createElement('div');
        wrap.className = 'q-video-wrap';
        const vid = document.createElement('video');
        vid.controls = true;
        vid.className = 'q-video';
        vid.setAttribute('preload', 'metadata');
        const src = document.createElement('source');
        src.src = q.video;
        src.type = 'video/mp4';
        vid.appendChild(src);
        wrap.appendChild(vid);
        card.appendChild(wrap);
    }

    const answersDiv = document.createElement('div');
    answersDiv.className = 'q-answers';
    answersDiv.id = `answers-${idx}`;

    const imageOnlyAnswers = Array.isArray(q.answers)
        && q.answers.length > 1
        && q.answers.every(a => a && a.image && !(a.text || '').trim());
    if (imageOnlyAnswers) {
        answersDiv.classList.add('image-grid');
    }

    q.answers.forEach((a, ai) => {
        const label = document.createElement('label');
        label.className = 'answer-label';
        label.htmlFor = `q${idx}_a${ai}`;
        label.dataset.correct = a.correct ? '1' : '0';

        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.id = `q${idx}_a${ai}`;
        cb.addEventListener('change', updateStats);

        const content = document.createElement('div');
        content.className = 'answer-content';

        if (a.text) {
            const span = document.createElement('span');
            span.className = 'answer-text';
            span.textContent = a.text;
            content.appendChild(span);
        }

        if (a.image) {
            const img = document.createElement('img');
            img.className = 'answer-image';
            img.src = a.image;
            img.alt = 'Вариант със снимка';
            img.loading = 'lazy';
            content.appendChild(img);
        }

        const icon = document.createElement('span');
        icon.className = 'answer-icon';

        label.appendChild(cb);
        label.appendChild(content);
        label.appendChild(icon);
        answersDiv.appendChild(label);
    });

    card.appendChild(answersDiv);

    const resultDiv = document.createElement('div');
    resultDiv.className = 'q-result';
    resultDiv.id = `result-${idx}`;
    card.appendChild(resultDiv);

    return card;
}

function updateStats() {
    const total = activeQuestions.length;
    const answered = countAnswered();
    document.getElementById('stat-total').textContent = `📋 ${total} въпроса`;
    document.getElementById('stat-answered').textContent = `✏️ ${answered} отговорени`;
    const pct = total > 0 ? (answered / total) * 100 : 0;
    document.getElementById('progress-bar').style.width = pct + '%';
}

function countAnswered() {
    let count = 0;
    activeQuestions.forEach((q, idx) => {
        const div = document.getElementById(`answers-${idx}`);
        if (!div) return;
        if (div.querySelectorAll('input[type="checkbox"]:checked').length > 0) count++;
    });
    return count;
}

function checkAnswers() {
    if (checked) return;
    checked = true;

    let numCorrect = 0;
    let numWrong = 0;
    wrongIds.clear();

    activeQuestions.forEach((q, idx) => {
        const answersDiv = document.getElementById(`answers-${idx}`);
        if (!answersDiv) return;

        answersDiv.classList.add('checked');
        let questionCorrect = true;

        answersDiv.querySelectorAll('.answer-label').forEach(label => {
            const cb = label.querySelector('input[type="checkbox"]');
            const icon = label.querySelector('.answer-icon');
            const correct = label.dataset.correct === '1';
            const ticked = cb.checked;

            if (correct && ticked) {
                label.classList.add('is-correct');
                icon.textContent = '✓';
            } else if (!correct && ticked) {
                label.classList.add('is-wrong');
                icon.textContent = '✗';
                questionCorrect = false;
            } else if (correct && !ticked) {
                label.classList.add('missed');
                icon.textContent = '!';
                questionCorrect = false;
            }
        });

        const resultDiv = document.getElementById(`result-${idx}`);
        if (questionCorrect) {
            numCorrect++;
            resultDiv.textContent = '✓ Верен отговор';
            resultDiv.className = 'q-result correct';
        } else {
            numWrong++;
            wrongIds.add(q.number);
            resultDiv.textContent = '✗ Грешен отговор';
            resultDiv.className = 'q-result wrong';
        }
        resultDiv.style.display = 'block';
    });

    showSummary(numCorrect, numWrong);

    if (numWrong === 0) {
        markTopicCompleted();
    }

    document.getElementById('btn-check').style.display = 'none';
    document.getElementById('btn-reset').style.display = '';
    if (numWrong > 0) document.getElementById('btn-retry').style.display = '';

    document.getElementById('summary').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function showSummary(correct, wrong) {
    const total = correct + wrong;
    const pct = total > 0 ? Math.round((correct / total) * 100) : 0;
    const el = document.getElementById('summary');

    if (wrong === 0) {
        el.className = 'all-correct';
        el.innerHTML = `
            <h2>🎉 Всички отговори са верни!</h2>
            <p>Отличен резултат за кръг ${round}.</p>
            <div class="score-row">
                <div class="score-item ok"><div class="val">${correct}</div><div class="lbl">верни</div></div>
                <div class="score-item"><div class="val">${pct}%</div><div class="lbl">точност</div></div>
            </div>`;
    } else {
        el.className = 'has-wrong';
        el.innerHTML = `
            <h2>📊 Резултат – кръг ${round}</h2>
            <p>Повтори ${wrong} грешни въпроса докато не ги отговориш правилно.</p>
            <div class="score-row">
                <div class="score-item ok" ><div class="val">${correct}</div><div class="lbl">верни</div></div>
                <div class="score-item err"><div class="val">${wrong}</div><div class="lbl">грешни</div></div>
                <div class="score-item"    ><div class="val">${pct}%</div><div class="lbl">точност</div></div>
            </div>
            <button class="summary-action" onclick="retryWrong()">🔁 Отвори страница с грешните въпроси</button>`;
    }
    el.style.display = 'block';
}

function retryWrong() {
    const wrongQuestions = sessionQuestions.filter(q => wrongIds.has(q.number));
    if (wrongQuestions.length === 0) {
        showCompletion();
        return;
    }

    const payload = {
        round: round + 1,
        questions: wrongQuestions
    };
    sessionStorage.setItem(RETRY_STORAGE_KEY, JSON.stringify(payload));
    window.location.href = `${window.location.pathname}?retry=1`;
}

function resetQuiz() {
    checked = false;
    const container = document.getElementById('questions-container');
    container.querySelectorAll('input[type="checkbox"]').forEach(cb => {
        cb.checked = false;
    });
    container.querySelectorAll('.answer-label').forEach(label => {
        label.classList.remove('is-correct', 'is-wrong', 'missed');
    });
    container.querySelectorAll('.q-answers').forEach(div => {
        div.classList.remove('checked');
    });
    container.querySelectorAll('.answer-icon').forEach(icon => {
        icon.textContent = '';
    });
    container.querySelectorAll('.q-result').forEach(result => {
        result.style.display = 'none';
    });
    document.getElementById('summary').style.display = 'none';
    document.getElementById('btn-check').style.display = '';
    document.getElementById('btn-retry').style.display = 'none';
    document.getElementById('btn-reset').style.display = 'none';
    updateStats();
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

function showCompletion() {
    document.getElementById('questions-container').style.display = 'none';
    document.getElementById('round-banner').style.display = 'none';
    document.getElementById('summary').style.display = 'none';
    document.getElementById('bottom-bar').style.display = 'none';
    const msg = round > 1
        ? `Отговори правилно на всички ${sessionQuestions.length} въпроса след ${round} кръга. Отлична работа!`
        : `Отговори правилно на всички ${sessionQuestions.length} въпроса от първия опит!`;
    document.getElementById('completion-msg').textContent = msg;
    document.getElementById('completion').style.display = 'block';
}

function restartAll() {
    sessionStorage.removeItem(RETRY_STORAGE_KEY);
    window.location.href = window.location.pathname;
}

window.addEventListener('scroll', () => {
    const btn = document.getElementById('scroll-top');
    btn.style.display = window.scrollY > 300 ? 'flex' : 'none';
});

window.checkAnswers = checkAnswers;
window.retryWrong = retryWrong;
window.resetQuiz = resetQuiz;
window.restartAll = restartAll;
