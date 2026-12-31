const state = {
  accessToken: sessionStorage.getItem('openbridge_access') || '',
  accessRequired: false,
  snapshotId: null,
  repository: null,
  history: [],
  busy: false,
  fixBusy: false,
  currentPlanId: null,
};

const $ = (id) => document.getElementById(id);
const toastTimer = { value: null };

function showToast(message) {
  const toast = $('toast');
  toast.textContent = message;
  toast.classList.add('show');
  clearTimeout(toastTimer.value);
  toastTimer.value = setTimeout(() => toast.classList.remove('show'), 4800);
}

function headers() {
  const result = { 'Content-Type': 'application/json' };
  if (state.accessToken) result['X-OpenBridge-Token'] = state.accessToken;
  return result;
}

async function getHealth() {
  try {
    const response = await fetch('/api/health', { headers: state.accessToken ? { 'X-OpenBridge-Token': state.accessToken } : {} });
    if (!response.ok) throw new Error('Health check failed');
    const data = await response.json();
    state.accessRequired = data.access_required;
    $('modelName').textContent = data.model || 'Modelo não identificado';
    const status = $('connectionStatus');
    if (data.nvidia_configured) {
      status.classList.add('online');
      status.innerHTML = '<i></i> SERVIÇO ONLINE';
    } else {
      status.classList.remove('online');
      status.innerHTML = '<i></i> API NVIDIA NÃO CONFIGURADA';
    }
    if (state.accessRequired && !data.access_authorized) {
      state.accessToken = '';
      sessionStorage.removeItem('openbridge_access');
      $('accessModal').classList.remove('hidden');
    } else {
      $('accessModal').classList.add('hidden');
    }
  } catch {
    $('connectionStatus').innerHTML = '<i></i> SERVIÇO INDISPONÍVEL';
  }
}

$('accessForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const candidate = $('accessToken').value.trim();
  try {
    const response = await fetch('/api/health', {
      headers: candidate ? { 'X-OpenBridge-Token': candidate } : {},
    });
    const data = await response.json();
    if (!response.ok || (data.access_required && !data.access_authorized)) throw new Error('invalid');
    state.accessToken = candidate;
    sessionStorage.setItem('openbridge_access', candidate);
    $('accessError').classList.add('hidden');
    $('accessModal').classList.add('hidden');
    showToast('Token de acesso aceito nesta sessão.');
  } catch {
    $('accessError').classList.remove('hidden');
  }
});

function safeText(element, value) { element.textContent = value ?? ''; }

function addMessage(role, content, streaming = false) {
  const wrapper = document.createElement('div');
  wrapper.className = `message ${role}`;
  const avatar = document.createElement('span');
  avatar.className = 'assistant-avatar';
  avatar.textContent = role === 'assistant' ? 'OB' : 'YOU';
  const body = document.createElement('div');
  const author = document.createElement('div');
  author.className = 'author';
  author.textContent = role === 'assistant' ? 'OPENBRIDGE · NEMOTRON' : 'VOCÊ';
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = content;
  body.append(author, bubble);
  wrapper.append(avatar, body);
  $('chatMessages').append(wrapper);
  $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
  return bubble;
}

function renderRepository(meta) {
  const repo = meta.repository;
  state.repository = repo;
  $('emptyState').classList.add('hidden');
  $('repoOverview').classList.remove('hidden');
  $('repoBadge').textContent = repo.private ? 'PRIVADO' : 'PÚBLICO';
  $('overviewSubtitle').textContent = 'Repositório conectado e inspecionado';
  safeText($('repoName'), repo.full_name);
  safeText($('repoDescription'), repo.description);
  $('repoLink').href = repo.html_url;
  $('statTree').textContent = repo.tree_files.toLocaleString('pt-BR');
  $('statRead').textContent = repo.files_analyzed.toLocaleString('pt-BR');
  $('statLanguage').textContent = repo.language;
  $('statBranch').textContent = repo.default_branch;
  const findings = repo.findings || [];
  $('findingCount').textContent = `${findings.length} itens`;
  $('findingsList').replaceChildren();
  if (findings.length === 0) {
    const ok = document.createElement('div');
    ok.className = 'finding info';
    ok.innerHTML = '<span class="finding-mark">✓</span><div><strong>Nenhum alerta heurístico</strong><p>As verificações básicas não encontraram itens para sinalizar. Isso não substitui testes ou auditoria.</p></div>';
    $('findingsList').append(ok);
  }
  for (const finding of findings) {
    const item = document.createElement('div');
    item.className = `finding ${finding.severity}`;
    const mark = document.createElement('span');
    mark.className = 'finding-mark';
    mark.textContent = finding.severity === 'high' ? '!' : finding.severity === 'low' ? '·' : '◇';
    const text = document.createElement('div');
    const title = document.createElement('strong');
    title.textContent = finding.title;
    const detail = document.createElement('p');
    detail.textContent = finding.detail;
    text.append(title, detail);
    item.append(mark, text);
    $('findingsList').append(item);
  }
  if (repo.tree_truncated) showToast('O GitHub marcou a árvore como truncada; a análise pode não incluir todos os arquivos.');
}

async function consumeEventStream(response, onEvent) {
  if (!response.ok) {
    let message = `Falha HTTP ${response.status}`;
    try { const data = await response.json(); message = data.detail || message; } catch {}
    throw new Error(message);
  }
  if (!response.body) throw new Error('O navegador não conseguiu abrir o fluxo de resposta.');
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');
    let boundary;
    while ((boundary = buffer.indexOf('\n\n')) !== -1) {
      const raw = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      let eventName = 'message';
      let dataText = '';
      for (const line of raw.split('\n')) {
        if (line.startsWith('event:')) eventName = line.slice(6).trim();
        if (line.startsWith('data:')) dataText += line.slice(5).trim();
      }
      if (dataText) {
        let payload;
        try { payload = JSON.parse(dataText); }
        catch { continue; }
        onEvent(eventName, payload);
      }
    }
  }
}

function setBusy(value) {
  state.busy = value;
  $('analyzeButton').disabled = value || state.fixBusy;
  $('chatButton').disabled = value || state.fixBusy || !state.snapshotId;
  $('chatInput').disabled = value || state.fixBusy || !state.snapshotId;
  $('fixInstructions').disabled = value || !state.snapshotId || state.fixBusy;
  $('prepareFixButton').disabled = value || !state.snapshotId || state.fixBusy;
  $('analysisStatus').classList.toggle('hidden', !value);
  $('analyzeButton').innerHTML = value ? '<span class="spinner"></span> Analisando…' : '<span>⌕</span> Analisar repositório <b>↗</b>';
}

$('analyzeForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const repositoryUrl = $('repoUrl').value.trim();
  const githubToken = $('githubToken').value.trim();
  if (!repositoryUrl) return;
  state.snapshotId = null;
  clearFixPlan();
  $('fixInstructions').value = '';
  state.history = [];
  $('chatMessages').replaceChildren();
  $('analysisOutput').textContent = '';
  $('chatButton').disabled = true;
  $('chatInput').disabled = true;
  setBusy(true);
  try {
    const response = await fetch('/api/analyze', {
      method: 'POST', headers: headers(),
      body: JSON.stringify({ repository_url: repositoryUrl, github_token: githubToken || null }),
    });
    let output = '';
    await consumeEventStream(response, (eventName, data) => {
      if (eventName === 'meta') {
        state.snapshotId = data.snapshot_id;
        renderRepository(data);
      } else if (eventName === 'delta') {
        output += data.text;
        $('analysisOutput').textContent = output;
        $('analysisOutput').scrollTop = $('analysisOutput').scrollHeight;
      } else if (eventName === 'error') {
        throw new Error(data.message || 'Falha na análise do modelo.');
      }
    });
    if (!output) $('analysisOutput').textContent = 'O modelo não retornou texto. Tente novamente.';
    $('chatInput').disabled = !state.snapshotId;
    $('chatButton').disabled = !state.snapshotId;
    if (state.snapshotId) addMessage('assistant', 'Repositório analisado. Pode perguntar sobre o código, os riscos e as próximas melhorias.');
  } catch (error) {
    showToast(error.message || 'Não foi possível analisar o repositório.');
    if (!$('analysisOutput').textContent) $('analysisOutput').textContent = `A análise não foi concluída.\n\n${error.message}`;
    if (error.message.includes('Token de acesso')) {
      state.accessToken = '';
      sessionStorage.removeItem('openbridge_access');
      $('accessModal').classList.remove('hidden');
    }
  } finally {
    setBusy(false);
  }
});

async function sendChat() {
  const prompt = $('chatInput').value.trim();
  if (!prompt || !state.snapshotId || state.busy) return;
  $('chatInput').value = '';
  state.history.push({ role: 'user', content: prompt });
  addMessage('user', prompt);
  const responseBubble = addMessage('assistant', '');
  setBusy(true);
  try {
    const response = await fetch('/api/chat', {
      method: 'POST', headers: headers(),
      body: JSON.stringify({ snapshot_id: state.snapshotId, messages: state.history.slice(-12) }),
    });
    let answer = '';
    await consumeEventStream(response, (eventName, data) => {
      if (eventName === 'delta') {
        answer += data.text;
        responseBubble.textContent = answer;
        $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
      } else if (eventName === 'error') {
        throw new Error(data.message || 'Erro ao consultar o modelo.');
      }
    });
    state.history.push({ role: 'assistant', content: answer || 'Não houve texto na resposta.' });
    if (!answer) responseBubble.textContent = 'O modelo não retornou texto. Tente novamente.';
  } catch (error) {
    responseBubble.textContent = `Não foi possível concluir a resposta: ${error.message}`;
    showToast(error.message);
  } finally {
    setBusy(false);
  }
}

$('chatForm').addEventListener('submit', (event) => { event.preventDefault(); sendChat(); });
$('chatInput').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); $('chatForm').requestSubmit(); }
});


function setFixBusy(value) {
  state.fixBusy = value;
  $('analyzeButton').disabled = value || state.busy;
  $('chatButton').disabled = value || state.busy || !state.snapshotId;
  $('chatInput').disabled = value || state.busy || !state.snapshotId;
  $('fixStatus').classList.toggle('hidden', !value);
  $('prepareFixButton').disabled = value || !state.snapshotId || state.busy;
  $('fixInstructions').disabled = value || !state.snapshotId || state.busy;
  $('createPrButton').disabled = value || !state.currentPlanId;
  $('prepareFixButton').innerHTML = value
    ? '<span class="spinner"></span> Preparando…'
    : '<span>✦</span> Preparar correção <b>↗</b>';
}

function clearFixPlan() {
  state.currentPlanId = null;
  $('fixPreview').classList.add('hidden');
  $('prResult').classList.add('hidden');
  $('fixChanges').replaceChildren();
  $('createPrButton').disabled = true;
}

$('fixForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const instructions = $('fixInstructions').value.trim();
  if (!state.snapshotId || !instructions || state.busy || state.fixBusy) return;
  clearFixPlan();
  setFixBusy(true);
  try {
    const response = await fetch('/api/fix/plan', {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify({ snapshot_id: state.snapshotId, instructions }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `Falha HTTP ${response.status}`);
    state.currentPlanId = data.plan_id;
    safeText($('fixSummary'), data.summary);
    safeText($('fixExpiry'), `Esta proposta expira em ${Math.ceil(data.expires_in_seconds / 60)} minutos.`);
    $('fixChanges').replaceChildren();
    for (const change of data.changes || []) {
      const card = document.createElement('article');
      card.className = 'fix-change';
      const head = document.createElement('div');
      head.className = 'fix-change-head';
      const path = document.createElement('strong');
      path.textContent = change.path;
      const label = document.createElement('span');
      label.textContent = 'DIFF PROPOSTO';
      head.append(path, label);
      const reason = document.createElement('p');
      reason.textContent = change.reason;
      const diff = document.createElement('pre');
      diff.textContent = `${change.diff || '(sem diff)'}${change.diff_truncated ? '\n… diff limitado na visualização' : ''}`;
      card.append(head, reason, diff);
      $('fixChanges').append(card);
    }
    $('fixPreview').classList.remove('hidden');
    $('createPrButton').disabled = false;
    showToast('Proposta pronta. Revise todos os arquivos antes de criar o Pull Request.');
  } catch (error) {
    showToast(error.message || 'Não foi possível preparar a correção.');
  } finally {
    setFixBusy(false);
  }
});

$('discardFixButton').addEventListener('click', () => {
  clearFixPlan();
  showToast('Proposta descartada. Nenhum arquivo foi alterado.');
});

$('createPrButton').addEventListener('click', async () => {
  if (!state.currentPlanId || state.fixBusy) return;
  const githubToken = $('githubToken').value.trim();
  if (!githubToken) {
    showToast('Informe um Fine-grained GitHub token no campo GITHUB TOKEN antes de criar o PR.');
    $('githubToken').focus();
    return;
  }
  const approved = window.confirm(
    'Criar uma branch e abrir um Pull Request com as alterações exibidas? A branch principal não será modificada. Revise o PR antes de fazer merge.'
  );
  if (!approved) return;

  setFixBusy(true);
  $('prResult').classList.add('hidden');
  $('createPrButton').disabled = true;
  try {
    const response = await fetch('/api/fix/pull-request', {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify({ plan_id: state.currentPlanId, github_token: githubToken }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `Falha HTTP ${response.status}`);
    const result = $('prResult');
    result.replaceChildren();
    const strong = document.createElement('strong');
    strong.textContent = `Pull Request #${data.number} criado com sucesso.`;
    const line = document.createElement('p');
    line.textContent = `Branch: ${data.head_branch} · Arquivos: ${(data.changed_files || []).join(', ')}`;
    const link = document.createElement('a');
    link.href = data.html_url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = 'Abrir Pull Request no GitHub ↗';
    result.append(strong, line, link);
    result.classList.remove('hidden');
    state.currentPlanId = null;
    showToast('Pull Request aberto. Confira os checks do GitHub Actions, se estiverem configurados no repositório.');
  } catch (error) {
    $('createPrButton').disabled = false;
    showToast(error.message || 'Não foi possível criar o Pull Request.');
  } finally {
    setFixBusy(false);
  }
});


getHealth();
