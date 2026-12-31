const state = {
  user: null,
  snapshotId: null,
  projectId: null,
  repository: null,
  history: [],
  projects: [],
  busy: false,
  planId: null,
  installPrompt: null,
  authMode: 'login',
  connectedGithub: false,
};

const $ = (id) => document.getElementById(id);
let toastTimer = 0;

function showToast(message) {
  const toast = $('toast');
  toast.textContent = message;
  toast.classList.add('show');
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove('show'), 4200);
}

function readCookie(name) {
  const match = document.cookie.split('; ').find((part) => part.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : '';
}

async function api(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = readCookie('openbridge_csrf');
    if (csrf) headers.set('X-CSRF-Token', csrf);
  }
  const response = await fetch(path, { ...options, method, headers, credentials: 'same-origin', cache: 'no-store' });
  const contentType = response.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) {
    const message = typeof data === 'object' && data ? (data.detail || data.message) : data;
    throw new Error(message || `Falha HTTP ${response.status}`);
  }
  return data;
}


function appendInlineMarkdown(parent, source) {
  const pattern = /(\[[^\]]+\]\(https?:\/\/[^\s)]+\)|\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*]+\*|_[^_]+_)/g;
  let cursor = 0;
  for (const match of source.matchAll(pattern)) {
    const token = match[0];
    const start = match.index ?? cursor;
    if (start > cursor) parent.append(document.createTextNode(source.slice(cursor, start)));
    if (token.startsWith('[')) {
      const linkMatch = token.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
      if (linkMatch) {
        const anchor = document.createElement('a');
        anchor.textContent = linkMatch[1];
        anchor.href = linkMatch[2];
        anchor.target = '_blank';
        anchor.rel = 'noopener noreferrer';
        parent.append(anchor);
      } else parent.append(document.createTextNode(token));
    } else if (token.startsWith('**') || token.startsWith('__')) {
      const strong = document.createElement('strong');
      strong.textContent = token.slice(2, -2);
      parent.append(strong);
    } else if (token.startsWith('`')) {
      const code = document.createElement('code');
      code.textContent = token.slice(1, -1);
      parent.append(code);
    } else {
      const emphasis = document.createElement('em');
      emphasis.textContent = token.slice(1, -1);
      parent.append(emphasis);
    }
    cursor = start + token.length;
  }
  if (cursor < source.length) parent.append(document.createTextNode(source.slice(cursor)));
}

function renderMarkdownInto(target, markdown) {
  const root = document.createElement('div');
  root.className = 'markdown-content';
  const lines = String(markdown || '').replace(/\r\n/g, '\n').split('\n');
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) { index += 1; continue; }
    if (line.trim().startsWith('```')) {
      const language = line.trim().slice(3).trim();
      const codeLines = [];
      index += 1;
      while (index < lines.length && !lines[index].trim().startsWith('```')) codeLines.push(lines[index++]);
      if (index < lines.length) index += 1;
      const pre = document.createElement('pre');
      const code = document.createElement('code');
      if (language) code.dataset.language = language;
      code.textContent = codeLines.join('\n');
      pre.append(code);
      root.append(pre);
      continue;
    }
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      const element = document.createElement(`h${heading[1].length}`);
      appendInlineMarkdown(element, heading[2]);
      root.append(element);
      index += 1;
      continue;
    }
    if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
      root.append(document.createElement('hr'));
      index += 1;
      continue;
    }
    if (/^\s*>\s?/.test(line)) {
      const quote = document.createElement('blockquote');
      while (index < lines.length && /^\s*>\s?/.test(lines[index])) {
        const paragraph = document.createElement('p');
        appendInlineMarkdown(paragraph, lines[index++].replace(/^\s*>\s?/, ''));
        quote.append(paragraph);
      }
      root.append(quote);
      continue;
    }
    const listMatch = line.match(/^\s*([-*+] |\d+[.)] )(.+)$/);
    if (listMatch) {
      const ordered = /^\d/.test(listMatch[1]);
      const list = document.createElement(ordered ? 'ol' : 'ul');
      while (index < lines.length) {
        const item = lines[index].match(/^\s*([-*+] |\d+[.)] )(.+)$/);
        if (!item || (/^\d/.test(item[1])) !== ordered) break;
        const li = document.createElement('li');
        appendInlineMarkdown(li, item[2]);
        list.append(li);
        index += 1;
      }
      root.append(list);
      continue;
    }
    const paragraphLines = [];
    while (index < lines.length && lines[index].trim() &&
      !/^```/.test(lines[index].trim()) &&
      !/^#{1,3}\s/.test(lines[index]) &&
      !/^\s*>/.test(lines[index]) &&
      !/^\s*([-*+] |\d+[.)] )/.test(lines[index]) &&
      !/^\s*([-*_])\1{2,}\s*$/.test(lines[index])) {
      paragraphLines.push(lines[index++].trim());
    }
    const paragraph = document.createElement('p');
    appendInlineMarkdown(paragraph, paragraphLines.join(' '));
    root.append(paragraph);
  }
  target.replaceChildren(root);
}

async function checkHealth() {
  try {
    const data = await api('/api/health');
    $('serviceState').classList.toggle('online', Boolean(data.nvidia_configured));
    $('serviceState').querySelector('span').textContent = data.nvidia_configured ? 'IA disponível' : 'IA aguardando configuração';
    if (!data.nvidia_configured) showToast('A conta pode ser criada, mas o administrador ainda precisa configurar a chave NVIDIA no servidor.');
  } catch {
    $('serviceState').classList.remove('online');
    $('serviceState').querySelector('span').textContent = 'Serviço indisponível';
  }
}

function setAuthMode(mode) {
  state.authMode = mode;
  const registering = mode === 'register';
  $('authTitle').textContent = registering ? 'Crie sua conta' : 'Entre no OpenBridge';
  $('authSubtitle').textContent = registering ? 'Crie seu espaço pessoal de desenvolvimento.' : 'Acesse seus projetos e continue de onde parou.';
  $('authSubmit').innerHTML = registering ? 'Criar minha conta <span>↗</span>' : 'Entrar na conta <span>↗</span>';
  $('authPassword').autocomplete = registering ? 'new-password' : 'current-password';
  $('authPassword').minLength = registering ? 10 : 1;
  $('authConfirmWrap').classList.toggle('hidden', !registering);
  $('authConfirmPassword').required = registering;
  $('authConfirmPassword').value = '';
  $('authSwitchText').textContent = registering ? 'Já tem uma conta?' : 'Ainda não tem uma conta?';
  $('authModeToggle').textContent = registering ? 'Entrar' : 'Criar conta';
  $('authError').classList.add('hidden');
}

function openAuth() {
  $('authModal').classList.remove('hidden');
  $('authClose').classList.add('hidden');
}

function closeAuth() {
  if (!state.user) return;
  $('authModal').classList.add('hidden');
}

async function loadCurrentUser() {
  try {
    const data = await api('/api/auth/me');
    state.user = data.user;
    $('authModal').classList.add('hidden');
    $('userEmail').textContent = state.user.email;
    $('userAvatar').textContent = state.user.email.charAt(0).toUpperCase();
    await Promise.all([loadProjects(), loadGithubStatus()]);
    return true;
  } catch {
    state.user = null;
    openAuth();
    return false;
  }
}

$('authForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = $('authSubmit');
  const email = $('authEmail').value.trim();
  const password = $('authPassword').value;
  const confirmation = $('authConfirmPassword').value;
  if (state.authMode === 'register' && password !== confirmation) {
    $('authError').textContent = 'As senhas não coincidem.';
    $('authError').classList.remove('hidden');
    return;
  }
  button.disabled = true;
  $('authError').classList.add('hidden');
  try {
    await api(state.authMode === 'register' ? '/api/auth/register' : '/api/auth/login', {
      method: 'POST', body: JSON.stringify({ email, password }),
    });
    $('authPassword').value = '';
    $('authConfirmPassword').value = '';
    await loadCurrentUser();
    showToast(state.authMode === 'register' ? 'Conta criada. Bem-vindo ao OpenBridge!' : 'Sessão iniciada com segurança.');
  } catch (error) {
    $('authError').textContent = error.message;
    $('authError').classList.remove('hidden');
  } finally {
    button.disabled = false;
  }
});

$('authModeToggle').addEventListener('click', () => setAuthMode(state.authMode === 'login' ? 'register' : 'login'));
$('authClose').addEventListener('click', closeAuth);

$('logoutButton').addEventListener('click', async () => {
  try { await api('/api/auth/logout', { method: 'POST' }); } catch (error) { showToast(error.message); }
  state.user = null;
  state.snapshotId = null;
  state.projectId = null;
  state.repository = null;
  state.history = [];
  openAuth();
});

async function loadProjects() {
  try {
    const data = await api('/api/projects');
    state.projects = data.projects || [];
    $('projectCount').textContent = String(state.projects.length);
    renderProjects();
  } catch (error) {
    showToast(error.message || 'Não foi possível carregar seus projetos.');
  }
}

function renderProjects() {
  const list = $('projectList');
  list.replaceChildren();
  if (!state.projects.length) {
    const empty = document.createElement('div');
    empty.className = 'project-empty';
    empty.textContent = 'Seus projetos aparecerão aqui.';
    list.append(empty);
    return;
  }
  for (const project of state.projects.slice(0, 20)) {
    const button = document.createElement('button');
    button.className = 'project-link';
    button.type = 'button';
    button.title = project.full_name;
    const dot = document.createElement('span');
    dot.className = 'project-dot';
    const label = document.createElement('span');
    label.textContent = project.full_name;
    button.append(dot, label);
    button.addEventListener('click', () => openProject(project.id));
    list.append(button);
  }
}

async function openProject(projectId) {
  try {
    const data = await api(`/api/projects/${encodeURIComponent(projectId)}`);
    const project = data.project;
    state.projectId = project.id;
    state.snapshotId = null;
    state.repository = {
      full_name: project.full_name, html_url: project.repository_url,
      description: project.description, default_branch: project.default_branch,
      language: project.language, stars: project.stars, private: project.is_private,
      files_analyzed: project.files_analyzed, tree_files: project.tree_files,
      findings: project.findings || [], tree_truncated: false,
    };
    showWorkspace();
    renderRepository({ repository: state.repository });
    renderMarkdownInto($('analysisOutput'), project.analysis_text || 'Este projeto ainda não tem um relatório salvo. Faça uma nova análise para atualizar os dados.');
    $('analysisCaption').textContent = 'Projeto salvo na sua conta · reanalise para conversar e editar';
    $('chatMessages').replaceChildren();
    addChatMessage('assistant', 'Este é um projeto salvo no seu histórico. Faça uma nova análise para ativar o chat contextual e preparar operações no código.');
    $('chatInput').disabled = true;
    $('chatButton').disabled = true;
    $('workspaceInstructions').disabled = true;
    $('prepareWorkspaceButton').disabled = true;
    $('currentBreadcrumb').textContent = project.full_name;
    $('sidebar').classList.remove('mobile-open');
  } catch (error) {
    showToast(error.message);
  }
}

function showWorkspace() {
  $('welcome').classList.add('hidden');
  $('startCard').classList.add('hidden');
  $('workspaceView').classList.remove('hidden');
  $('currentBreadcrumb').textContent = state.repository?.full_name || 'Projeto';
  $('chatInput').disabled = !state.snapshotId;
  $('chatButton').disabled = !state.snapshotId;
  $('workspaceInstructions').disabled = !state.snapshotId;
  $('prepareWorkspaceButton').disabled = !state.snapshotId;
}

function resetWorkspace() {
  state.snapshotId = null;
  state.projectId = null;
  state.repository = null;
  state.history = [];
  state.planId = null;
  $('welcome').classList.remove('hidden');
  $('startCard').classList.remove('hidden');
  $('workspaceView').classList.add('hidden');
  $('repoUrl').value = '';
  $('analysisOutput').textContent = '';
  $('chatMessages').replaceChildren();
  $('workspacePreview').classList.add('hidden');
  $('workspaceResult').classList.add('hidden');
  $('workspaceInstructions').value = '';
  $('currentBreadcrumb').textContent = 'Novo projeto';
  $('sidebar').classList.remove('mobile-open');
  $('repoUrl').focus();
}

$('newTaskButton').addEventListener('click', resetWorkspace);
$('workspaceNav').addEventListener('click', () => {
  if (state.snapshotId || state.repository) $('workspaceView').scrollIntoView({ behavior: 'smooth' });
  else $('startCard').scrollIntoView({ behavior: 'smooth' });
  $('sidebar').classList.remove('mobile-open');
});
$('projectsNav').addEventListener('click', () => $('projectList').scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
$('refreshProjects').addEventListener('click', loadProjects);
$('mobileMenu').addEventListener('click', () => $('sidebar').classList.toggle('mobile-open'));

function renderRepository(meta) {
  const repo = meta.repository;
  state.repository = repo;
  $('repoName').textContent = repo.full_name || 'Repositório';
  $('repoDescription').textContent = repo.description || 'Sem descrição';
  $('repoLink').href = repo.html_url || '#';
  $('repoVisibility').textContent = repo.private ? 'PRIVADO' : 'PÚBLICO';
  $('statLanguage').textContent = repo.language || '—';
  $('statBranch').textContent = repo.default_branch || '—';
  $('statRead').textContent = Number(repo.files_analyzed || 0).toLocaleString('pt-BR');
  $('statTree').textContent = Number(repo.tree_files || 0).toLocaleString('pt-BR');
  const findings = repo.findings || [];
  $('findingCount').textContent = `${findings.length} ${findings.length === 1 ? 'alerta' : 'alertas'}`;
  const list = $('findingsList');
  list.replaceChildren();
  if (!findings.length) {
    const item = document.createElement('div');
    item.className = 'finding finding-info';
    item.innerHTML = '<span class="finding-mark">✓</span><div><strong>Nenhum alerta heurístico nesta amostra</strong><p>Isso não substitui testes, análise estática ou auditoria de segurança.</p></div>';
    list.append(item);
  }
  for (const finding of findings) {
    const item = document.createElement('div');
    item.className = `finding finding-${finding.severity || 'medium'}`;
    const mark = document.createElement('span');
    mark.className = 'finding-mark';
    mark.textContent = finding.severity === 'high' ? '!' : finding.severity === 'low' ? '·' : '◇';
    const body = document.createElement('div');
    const title = document.createElement('strong');
    title.textContent = finding.title || 'Verificação';
    const detail = document.createElement('p');
    detail.textContent = finding.detail || '';
    body.append(title, detail);
    item.append(mark, body);
    list.append(item);
  }
  if (repo.tree_truncated) showToast('A árvore do GitHub foi truncada; alguns caminhos podem não ter sido analisados.');
}

async function consumeEventStream(response, onEvent) {
  if (!response.ok) {
    let message = `Falha HTTP ${response.status}`;
    try { const data = await response.json(); message = data.detail || message; } catch { /* keep fallback */ }
    throw new Error(message);
  }
  if (!response.body) throw new Error('O navegador não conseguiu abrir a resposta em streaming.');
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');
    let boundary;
    while ((boundary = buffer.indexOf('\n\n')) >= 0) {
      const raw = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      let eventName = 'message';
      let dataText = '';
      for (const line of raw.split('\n')) {
        if (line.startsWith('event:')) eventName = line.slice(6).trim();
        else if (line.startsWith('data:')) dataText += line.slice(5).trim();
      }
      if (!dataText) continue;
      let payload;
      try { payload = JSON.parse(dataText); } catch { continue; }
      await onEvent(eventName, payload);
    }
  }
}

$('startForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!state.user) return openAuth();
  const repositoryUrl = $('repoUrl').value.trim();
  if (!repositoryUrl) return;
  state.busy = true;
  state.snapshotId = null;
  state.history = [];
  $('analysisOutput').textContent = '';
  $('analysisCaption').innerHTML = '<span class="tiny-spinner"></span> Conectando ao GitHub e preparando a análise…';
  $('analyzeButton').disabled = true;
  $('analyzeButton').innerHTML = '<span class="button-spinner"></span> Analisando…';
  $('workspacePreview').classList.add('hidden');
  $('workspaceResult').classList.add('hidden');
  $('chatMessages').replaceChildren();
  try {
    const response = await fetch('/api/analyze', {
      method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': readCookie('openbridge_csrf') },
      body: JSON.stringify({ repository_url: repositoryUrl }),
    });
    let output = '';
    await consumeEventStream(response, (name, data) => {
      if (name === 'meta') {
        state.snapshotId = data.snapshot_id;
        state.projectId = data.project_id;
        renderRepository(data);
        showWorkspace();
        $('analysisCaption').innerHTML = '<span class="tiny-spinner"></span> Nemotron está revisando arquitetura, código e riscos…';
      } else if (name === 'delta') {
        output += data.text;
        $('analysisOutput').textContent = output;
        $('analysisOutput').scrollTop = $('analysisOutput').scrollHeight;
      } else if (name === 'error') {
        throw new Error(data.message || 'Falha durante a análise.');
      } else if (name === 'done') {
        $('analysisCaption').textContent = 'Análise concluída · relatório salvo na sua conta';
      }
    });
    if (!output) output = 'O modelo não retornou texto nesta análise.';
    renderMarkdownInto($('analysisOutput'), output);
    $('chatInput').disabled = !state.snapshotId;
    $('chatButton').disabled = !state.snapshotId;
    $('workspaceInstructions').disabled = !state.snapshotId;
    $('prepareWorkspaceButton').disabled = !state.snapshotId;
    addChatMessage('assistant', 'Análise concluída. Agora posso responder sobre o código e preparar operações revisáveis no repositório.');
    await loadProjects();
  } catch (error) {
    showToast(error.message || 'Não foi possível analisar o repositório.');
    $('analysisCaption').textContent = 'Não foi possível concluir a análise';
  } finally {
    state.busy = false;
    $('analyzeButton').disabled = false;
    $('analyzeButton').innerHTML = 'Analisar projeto <span>↗</span>';
  }
});

function addChatMessage(role, content, streaming = false) {
  const wrapper = document.createElement('div');
  wrapper.className = `chat-message ${role}`;
  const avatar = document.createElement('div');
  avatar.className = `chat-avatar ${role === 'user' ? 'user-avatar-small' : ''}`;
  avatar.textContent = role === 'assistant' ? '✳' : (state.user?.email?.charAt(0).toUpperCase() || 'V');
  const body = document.createElement('div');
  body.className = 'chat-message-body';
  const author = document.createElement('div');
  author.className = 'chat-author';
  author.textContent = role === 'assistant' ? 'OPENBRIDGE · NEMOTRON' : 'VOCÊ';
  const bubble = document.createElement('div');
  bubble.className = 'chat-bubble';
  bubble.textContent = content;
  if (streaming) bubble.classList.add('streaming-text');
  body.append(author, bubble);
  wrapper.append(avatar, body);
  $('chatMessages').append(wrapper);
  $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
  return bubble;
}

$('chatForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const content = $('chatInput').value.trim();
  if (!content || !state.snapshotId || state.busy) return;
  state.history.push({ role: 'user', content });
  addChatMessage('user', content);
  $('chatInput').value = '';
  $('chatInput').style.height = 'auto';
  const bubble = addChatMessage('assistant', '', true);
  $('chatButton').disabled = true;
  try {
    const response = await fetch('/api/chat', {
      method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': readCookie('openbridge_csrf') },
      body: JSON.stringify({ snapshot_id: state.snapshotId, messages: state.history.slice(-20) }),
    });
    let answer = '';
    await consumeEventStream(response, (name, data) => {
      if (name === 'delta') {
        answer += data.text;
        bubble.textContent = answer;
        $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
      } else if (name === 'error') throw new Error(data.message || 'Falha na resposta.');
    });
    bubble.classList.remove('streaming-text');
    if (!answer) answer = 'Não recebi uma resposta do modelo.';
    renderMarkdownInto(bubble, answer);
    state.history.push({ role: 'assistant', content: answer });
  } catch (error) {
    bubble.classList.remove('streaming-text');
    bubble.textContent = `Não foi possível responder: ${error.message}`;
    showToast(error.message);
  } finally {
    $('chatButton').disabled = false;
  }
});

$('chatInput').addEventListener('input', () => {
  const input = $('chatInput');
  input.style.height = 'auto';
  input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
});
$('chatInput').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    $('chatForm').requestSubmit();
  }
});

$('workspaceForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const instructions = $('workspaceInstructions').value.trim();
  if (!state.snapshotId || instructions.length < 8 || state.busy) return;
  state.busy = true;
  $('prepareWorkspaceButton').disabled = true;
  $('prepareWorkspaceButton').innerHTML = '<span class="button-spinner"></span> Preparando…';
  $('workspaceResult').classList.add('hidden');
  try {
    const result = await api('/api/workspace/plan', {
      method: 'POST', body: JSON.stringify({ snapshot_id: state.snapshotId, instructions }),
    });
    state.planId = result.plan_id;
    $('workspaceSummary').textContent = result.summary;
    const list = $('operationList');
    list.replaceChildren();
    for (const operation of result.operations) {
      const card = document.createElement('article');
      card.className = 'operation-card';
      const heading = document.createElement('div');
      heading.className = 'operation-heading';
      const path = document.createElement('strong');
      path.textContent = operation.path;
      const action = document.createElement('span');
      action.className = `operation-type type-${operation.action}`;
      action.textContent = ({ create: 'CRIAR ARQUIVO', update: 'ATUALIZAR', delete: 'EXCLUIR ARQUIVO', mkdir: 'CRIAR PASTA', rmdir: 'EXCLUIR PASTA' })[operation.action] || operation.action;
      heading.append(path, action);
      const reason = document.createElement('p');
      reason.textContent = operation.reason;
      card.append(heading, reason);
      if (operation.affected_files?.length) {
        const affected = document.createElement('div');
        affected.className = 'affected-files';
        affected.textContent = `Arquivos afetados (${operation.affected_files.length}): ${operation.affected_files.join(', ')}`;
        card.append(affected);
      }
      if (operation.diff) {
        const details = document.createElement('details');
        const summary = document.createElement('summary');
        summary.textContent = 'Ver prévia das alterações';
        const pre = document.createElement('pre');
        pre.textContent = operation.diff;
        details.append(summary, pre);
        card.append(details);
      }
      list.append(card);
    }
    $('workspacePreview').classList.remove('hidden');
    showToast('Proposta pronta. Confira cada operação antes de publicar.');
  } catch (error) {
    showToast(error.message || 'Não foi possível preparar as alterações.');
  } finally {
    state.busy = false;
    $('prepareWorkspaceButton').disabled = false;
    $('prepareWorkspaceButton').innerHTML = 'Preparar alterações <span>✦</span>';
  }
});

$('discardWorkspaceButton').addEventListener('click', () => {
  state.planId = null;
  $('workspacePreview').classList.add('hidden');
  $('workspaceInstructions').value = '';
  showToast('Proposta descartada.');
});

$('publishWorkspaceButton').addEventListener('click', async () => {
  if (!state.planId) return;
  const button = $('publishWorkspaceButton');
  button.disabled = true;
  button.textContent = 'Publicando branch e PR…';
  try {
    const result = await api('/api/workspace/pull-request', {
      method: 'POST', body: JSON.stringify({ plan_id: state.planId }),
    });
    const banner = $('workspaceResult');
    banner.replaceChildren();
    const title = document.createElement('strong');
    title.textContent = `Pull Request #${result.number} criado.`;
    const link = document.createElement('a');
    link.href = result.html_url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = 'Abrir no GitHub ↗';
    banner.append(title, document.createTextNode(' '), link);
    banner.classList.remove('hidden');
    $('workspacePreview').classList.add('hidden');
    state.planId = null;
    showToast('Pull Request criado em uma branch separada.');
  } catch (error) {
    showToast(error.message || 'Não foi possível criar o Pull Request.');
  } finally {
    button.disabled = false;
    button.innerHTML = 'Criar Pull Request <span>↗</span>';
  }
});


$('factoryNav')?.addEventListener('click', () => {
  $('factorySection').scrollIntoView({ behavior: 'smooth', block: 'start' });
  $('sidebar').classList.remove('mobile-open');
});

$('factoryMinecraft')?.addEventListener('change', () => {
  const version = $('factoryMinecraft').value.trim();
  const parts = version.split('.').map(Number);
  if (parts[0] > 26 || (parts[0] === 26 && parts[1] >= 1)) $('factoryJava').value = '25';
  else if (parts[0] === 1 && parts[1] >= 21) $('factoryJava').value = '21';
  else $('factoryJava').value = '17';
});

$('factoryPlatform')?.addEventListener('change', () => {
  const platform = $('factoryPlatform').value;
  $('factoryDescription').placeholder = platform === 'paper'
    ? 'Ex.: Crie um plugin Paper completo de caixas misteriosas com menus, raridades, animações, comandos, permissões, SQLite, mensagens em português e proteção contra duplicação…'
    : 'Ex.: Crie um mod Fabric com novos minérios, ferramentas, receitas, efeitos, itens balanceados, registro de conteúdo e tradução em português…';
});

$('factoryForm')?.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!state.user) {
    openAuth();
    return;
  }
  const payload = {
    platform: $('factoryPlatform').value,
    name: $('factoryName').value.trim(),
    minecraft_version: $('factoryMinecraft').value.trim(),
    java_version: Number($('factoryJava').value),
    visibility: $('factoryVisibility').value,
    description: $('factoryDescription').value.trim(),
  };
  if (payload.platform === 'fabric' && !state.connectedGithub) {
    showToast('Conecte seu GitHub em Integrações antes de gerar o projeto.');
    openGithubModal();
    return;
  }
  if (!state.connectedGithub) {
    showToast('Conecte seu GitHub em Integrações para criar o repositório.');
    openGithubModal();
    return;
  }
  const button = $('factoryCreateButton');
  button.disabled = true;
  button.innerHTML = '<span class="button-spinner"></span> Gerando…';
  $('factoryResult').classList.add('hidden');
  $('factoryStatus').classList.remove('hidden');
  $('factoryStatusTitle').textContent = 'A IA está criando seu projeto…';
  $('factoryStatusText').textContent = payload.platform === 'fabric'
    ? 'Consultando versões compatíveis do Fabric, escrevendo o código e preparando o repositório.'
    : 'Escrevendo as classes Java, preparando o Gradle e criando o repositório privado.';
  try {
    const result = await api('/api/factory/create', { method: 'POST', body: JSON.stringify(payload) });
    $('factoryStatusTitle').textContent = 'Repositório criado. Compilação iniciada pelo GitHub Actions.';
    $('factoryStatusText').textContent = 'O OpenBridge já enviou os arquivos; acompanhe o workflow para saber se o JAR foi compilado.';
    $('factoryResultTitle').textContent = `${result.repository} · ${result.visibility}`;
    $('factoryResultSummary').textContent = result.summary || 'Projeto Minecraft gerado.';
    $('factoryRepoLink').href = result.html_url;
    $('factoryActionsLink').href = result.actions_url;
    $('factoryArtifactHint').textContent = result.artifact_instructions || 'Abra a execução concluída no GitHub Actions e baixe o JAR em Artifacts.';
    $('factoryResult').classList.remove('hidden');
    $('factoryResult').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    showToast('Repositório criado. O GitHub Actions está responsável pela compilação.');
    await loadProjects();
  } catch (error) {
    $('factoryStatusTitle').textContent = 'Não foi possível concluir a criação.';
    $('factoryStatusText').textContent = error.message || 'Confira o token do GitHub e tente novamente.';
    showToast(error.message || 'Falha ao criar o projeto Minecraft.');
  } finally {
    button.disabled = false;
    button.innerHTML = 'Criar projeto e compilar <span>✦</span>';
  }
});

$('settingsButton').addEventListener('click', openGithubModal);
$('connectInline').addEventListener('click', openGithubModal);
$('githubButton')?.addEventListener('click', openGithubModal);

async function loadGithubStatus() {
  try {
    const data = await api('/api/account/github-token');
    state.connectedGithub = data.connected;
    $('githubStatus').textContent = data.connected ? `Token conectado: ${data.masked}` : 'Nenhum token conectado.';
    $('removeGithubToken').disabled = !data.connected;
  } catch { /* authentication state is handled separately */ }
}

async function openGithubModal() {
  $('githubModal').classList.remove('hidden');
  $('githubError').classList.add('hidden');
  await loadGithubStatus();
}
$('githubClose').addEventListener('click', () => $('githubModal').classList.add('hidden'));
$('githubForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const token = $('githubTokenInput').value.trim();
  if (!token) return showToast('Informe um token do GitHub.');
  try {
    const result = await api('/api/account/github-token', { method: 'PUT', body: JSON.stringify({ token }) });
    $('githubTokenInput').value = '';
    $('githubStatus').textContent = `Token conectado: ${result.masked}`;
    $('removeGithubToken').disabled = false;
    state.connectedGithub = true;
    showToast('Token armazenado criptografado na sua conta.');
  } catch (error) {
    $('githubError').textContent = error.message;
    $('githubError').classList.remove('hidden');
  }
});
$('removeGithubToken').addEventListener('click', async () => {
  try {
    await api('/api/account/github-token', { method: 'DELETE' });
    $('githubTokenInput').value = '';
    $('githubStatus').textContent = 'Nenhum token conectado.';
    $('removeGithubToken').disabled = true;
    state.connectedGithub = false;
    showToast('Token removido da sua conta.');
  } catch (error) { showToast(error.message); }
});

for (const button of document.querySelectorAll('[data-prompt]')) {
  button.addEventListener('click', () => {
    $('workspaceInstructions').value = button.dataset.prompt;
    if (state.snapshotId) {
      $('workspaceInstructions').scrollIntoView({ behavior: 'smooth', block: 'center' });
      $('workspaceInstructions').focus();
    } else {
      $('repoUrl').focus();
      showToast('Conecte um repositório primeiro; depois use esta sugestão.');
    }
  });
}

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault();
  state.installPrompt = event;
  $('installButton').classList.add('install-ready');
  $('installSideButton').classList.add('install-ready');
});
async function installApp() {
  if (state.installPrompt) {
    state.installPrompt.prompt();
    await state.installPrompt.userChoice;
    state.installPrompt = null;
    $('installButton').classList.remove('install-ready');
    $('installSideButton').classList.remove('install-ready');
  } else {
    showToast('No Android: abra o menu ⋮ do Chrome e escolha “Instalar app” ou “Adicionar à tela inicial”.');
  }
}
$('installButton').addEventListener('click', installApp);
$('installSideButton').addEventListener('click', installApp);
window.addEventListener('keydown', (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    resetWorkspace();
  }
  if (event.key === 'Escape') {
    $('githubModal').classList.add('hidden');
    closeAuth();
  }
});
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/static/service-worker.js').catch(() => {}));
}

async function boot() {
  setAuthMode('login');
  await checkHealth();
  await loadCurrentUser();
}
boot();
