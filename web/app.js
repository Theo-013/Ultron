const byId = (id) => document.getElementById(id);
const view = byId('conversation');
const welcome = byId('welcome');
const form = byId('composer');
const input = byId('prompt');
const status = byId('status');
let chatId = crypto.randomUUID();
let files = [];
let history = [];
let busy = false;
let requests = 0;

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed.');
  return data;
}

function showMessage(role, content, model = '') {
  welcome.remove();
  const message = document.createElement('article');
  message.className = role;
  const title = document.createElement('strong');
  title.textContent = role === 'user' ? 'You' : model ? `Ultron Â· ${model}` : 'Ultron';
  message.append(title);
  if (role === 'assistant') message.append(renderReply(content));
  else message.append(document.createTextNode(content));
  view.append(message);
  view.scrollTop = view.scrollHeight;
}

function renderReply(content) {
  const output = document.createElement('div');
  output.className = 'reply';
  let list = null;
  let code = null;
  for (const line of content.split('\n')) {
    if (line.trimStart().startsWith('```')) {
      list = null;
      if (code) code = null;
      else {
        const pre = document.createElement('pre');
        code = document.createElement('code');
        pre.append(code);
        output.append(pre);
      }
      continue;
    }
    if (code) {
      code.append(document.createTextNode(line + '\n'));
      continue;
    }
    const heading = line.match(/^#{1,6}\s+(.+)$/);
    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    if (bullet) {
      if (!list) {
        list = document.createElement('ul');
        output.append(list);
      }
      const item = document.createElement('li');
      appendInline(item, bullet[1]);
      list.append(item);
      continue;
    }
    list = null;
    if (!line.trim()) continue;
    const block = document.createElement(heading ? 'h3' : 'p');
    appendInline(block, heading ? heading[1] : line);
    output.append(block);
  }
  return output;
}

function appendInline(container, text) {
  for (const part of text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)) {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      const strong = document.createElement('b');
      strong.textContent = part.slice(2, -2);
      container.append(strong);
    } else if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      const code = document.createElement('code');
      code.textContent = part.slice(1, -1);
      container.append(code);
    } else {
      for (const segment of part.split(/(https:\/\/en\.wikipedia\.org\/wiki\/[^\s)]+)/g)) {
        if (segment.startsWith('https://en.wikipedia.org/wiki/')) {
          const link = document.createElement('a');
          link.href = segment;
          link.textContent = segment;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          container.append(link);
        } else {
          container.append(document.createTextNode(segment));
        }
      }
    }
  }
}

function renderHistory() {
  if (!history.length) {
    const empty = document.createElement('p');
    empty.className = 'empty-history';
    empty.textContent = 'No conversations yet';
    byId('history').replaceChildren(empty);
    return;
  }
  const search = byId('search').value.trim().toLowerCase();
  byId('history').replaceChildren(...history.filter((item) => item.title.toLowerCase().includes(search)).map((item) => {
    const button = document.createElement('button');
    button.textContent = item.title;
    button.disabled = busy;
    button.setAttribute('aria-current', String(item.id === chatId));
    button.onclick = () => openConversation(item.id);
    return button;
  }));
}

async function openConversation(id) {
  if (busy) return;
  try {
    const messages = await api('/api/chats/' + id);
    if (busy) return;
    chatId = id;
    files = [];
    renderFiles();
    view.replaceChildren(welcome);
    messages.forEach((message) => showMessage(message.role, message.content, message.model));
    renderHistory();
  } catch (error) {
    status.textContent = error.message;
  }
}

async function loadHistory() {
  history = await api('/api/chats');
  renderHistory();
}

function renderFiles() {
  byId('attachments').replaceChildren(...files.map((file, index) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = `Remove ${file.name}`;
    button.disabled = busy;
    button.onclick = () => {
      files.splice(index, 1);
      renderFiles();
    };
    return button;
  }));
}

function addFiles(incoming) {
  if (busy) return;
  status.textContent = '';
  for (const file of incoming) {
    if (files.length === 4 || file.size > 8 * 1024 * 1024) {
      status.textContent = 'Up to four files, 8 MB each.';
      continue;
    }
    files.push(file);
  }
  renderFiles();
}

function encode(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
    reader.onload = () => resolve({name: file.name, data: String(reader.result).split(',')[1]});
    reader.readAsDataURL(file);
  });
}

byId('new').onclick = () => {
  chatId = crypto.randomUUID();
  files = [];
  input.value = '';
  status.textContent = '';
  view.replaceChildren(welcome);
  renderFiles();
  renderHistory();
  input.focus();
};
byId('search').oninput = renderHistory;
byId('attach').onclick = () => byId('files').click();
byId('files').onchange = (event) => {
  addFiles(event.target.files);
  event.target.value = '';
};
form.ondragover = (event) => event.preventDefault();
form.ondrop = (event) => {
  event.preventDefault();
  addFiles(event.dataTransfer.files);
};
input.onpaste = (event) => {
  if (event.clipboardData.files.length) {
    event.preventDefault();
    addFiles(event.clipboardData.files);
  }
};
input.onkeydown = (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
};

form.onsubmit = async (event) => {
  event.preventDefault();
  const webQuery = byId('web-panel').open ? byId('web-query').value.trim() : '';
  const prompt = input.value.trim() || webQuery;
  const selected = [...byId('library-list').querySelectorAll('input:checked')];
  const libraryIds = selected.map((field) => Number(field.value));
  const names = [...files.map((file) => file.name), ...selected.map((field) => field.dataset.name)];
  if (busy || (!prompt && !names.length)) return;
  if (names.length > 4) {
    status.textContent = 'Choose up to four documents and attachments combined.';
    return;
  }
  busy = true;
  for (const key of ['send', 'background-send', 'new', 'attach', 'model']) byId(key).disabled = true;
  renderHistory();
  renderFiles();
  const research = byId('research').checked;
  status.textContent = research ? 'Collecting and checking document referencesâ€¦' : 'Running a local modelâ€¦';
  try {
    const background = event.submitter === byId('background-send');
    const requestId = background ? crypto.randomUUID() : chatId;
    const reply = await api(background ? '/api/jobs' : '/api/chat', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: requestId, prompt, research, search_library: byId('library-panel').open && byId('search-library').checked, web_query: webQuery, library_ids: libraryIds, model: byId('model').value, files: await Promise.all(files.map(encode))}),
    });
    if (webQuery && byId('web-query').value.trim() === webQuery) byId('web-query').value = '';
    if (background) {
      input.value = '';
      files = [];
      status.textContent = 'Queued in a separate conversation.';
      void refreshJobs();
      return;
    }
    showMessage('user', (prompt || 'Describe or summarize the attachments.') +
      (names.length ? '\n\nAttachments: ' + names.join(', ') : ''));
    showMessage('assistant', reply.content, reply.model);
    byId('request-count').textContent = String(++requests);
    byId('active-model').textContent = reply.model;
    input.value = '';
    files = [];
    status.textContent = '';
    await loadHistory();
  } catch (error) {
    status.textContent = error.message;
  } finally {
    busy = false;
    for (const key of ['send', 'background-send', 'new', 'attach', 'model']) byId(key).disabled = false;
    renderHistory();
    renderFiles();
  }
};

const modelRoles = new Map([
  ['qwen3.5:9b', 'Research'],
  ['qwen3.5:4b', 'General'],
  ['qwen2.5-coder:latest', 'Coding'],
  ['gemma3:4b', 'Vision'],
  ['deepseek-r1:7b', 'Reasoning'],
  ['llama3.1:8b', 'Writing'],
  ['llama3.2:latest', 'Chat'],
  ['phi3:mini', 'Lightweight'],
]);

function modelLabel(model) {
  const role = modelRoles.get(model) ||
    (/coder|codegen/i.test(model) ? 'Coding' : /vision|llava/i.test(model) ? 'Vision' : 'General');
  return model + ' (' + role + ')';
}

api('/api/models').then((models) => {
  byId('connection').textContent = `Ollama connected Â· ${models.length} models`;
  byId('model-count').textContent = String(models.length);
  for (const model of models) {
    if (!/embed/i.test(model)) byId('model').add(new Option(modelLabel(model), model));
  }
}).catch((error) => { byId('connection').textContent = error.message; });
loadHistory().catch((error) => { status.textContent = error.message; });

const system = byId('system');
const systemToggle = byId('system-toggle');
function setSystemPanel(open) {
  system.hidden = !open;
  systemToggle.setAttribute('aria-expanded', String(open));
  document.body.classList.toggle('system-hidden', !open);
}
setSystemPanel(!matchMedia('(max-width: 900px)').matches);
systemToggle.onclick = () => setSystemPanel(system.hidden);
byId('system-close').onclick = () => {
  setSystemPanel(false);
  systemToggle.focus();
};
const hour = new Date().getHours();
byId('greeting').textContent = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';

function renderLibrary(documents) {
  const target = byId('library-list');
  const selected = new Set([...target.querySelectorAll('input:checked')].map((field) => field.value));
  target.replaceChildren(...documents.map((item) => {
    const label = document.createElement('label');
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.value = item.id;
    checkbox.checked = selected.has(String(item.id));
    checkbox.dataset.name = item.name;
    label.append(checkbox, document.createTextNode(item.name));
    return label;
  }));
}
byId('library-panel').addEventListener('toggle', async (event) => {
  if (!event.target.open) return;
  try { renderLibrary(await api('/api/library')); }
  catch (error) { status.textContent = error.message; }
});
byId('library-add').onclick = () => byId('library-files').click();
byId('library-files').onchange = async (event) => {
  const chosen = [...event.target.files];
  event.target.value = '';
  if (!chosen.length) return;
  if (chosen.length > 4 || chosen.some((file) => file.size > 8 * 1024 * 1024)) {
    status.textContent = 'Choose up to four files, 8 MB each.';
    return;
  }
  const button = byId('library-add');
  button.disabled = true;
  status.textContent = 'Indexing documents…';
  try {
    const documents = await api('/api/library', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({files: await Promise.all(chosen.map(encode))}),
    });
    renderLibrary(documents);
    status.textContent = 'Documents saved.';
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
};

let completedJobs = new Set();
async function refreshJobs() {
  try {
    const jobs = await api('/api/jobs');
    const complete = new Set(jobs.filter((job) => job.state === 'Complete').map((job) => job.id));
    if ([...complete].some((id) => !completedJobs.has(id))) await loadHistory();
    completedJobs = complete;
    byId('jobs').replaceChildren(...jobs.map((job) => {
      const row = document.createElement('div');
      row.className = 'metric job';
      const title = document.createElement('strong');
      title.textContent = job.title;
      title.style.gridColumn = '1 / -1';
      row.append(title);
      const state = document.createElement('span');
      state.textContent = job.error ? job.state + ': ' + job.error : job.state;
      row.append(state);
      const action = job.state === 'Complete' ? 'Open' : job.can_retry ? 'Retry' :
        !job.terminal && job.state !== 'Saving' ? 'Cancel' : '';
      if (action) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'utility';
        button.textContent = action;
        button.onclick = async () => {
          if (action === 'Open') return openConversation(job.chat_id);
          button.disabled = true;
          try {
            await api('/api/jobs/' + job.id + '/' + action.toLowerCase(), {
              method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}',
            });
            await refreshJobs();
          } catch (error) { status.textContent = error.message; button.disabled = false; }
        };
        row.append(button);
      }
      return row;
    }));
  } catch (error) { byId('jobs').textContent = error.message; }
}
void refreshJobs();
setInterval(refreshJobs, 2500);
