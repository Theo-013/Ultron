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
  title.textContent = role === 'user' ? 'You' : model ? `Ultron · ${model}` : 'Ultron';
  message.append(title, document.createTextNode(content));
  view.append(message);
  view.scrollTop = view.scrollHeight;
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
    button.onclick = async () => {
      try {
        const messages = await api(`/api/chats/${item.id}`);
        if (busy) return;
        chatId = item.id;
        files = [];
        renderFiles();
        view.replaceChildren(welcome);
        messages.forEach((message) => showMessage(message.role, message.content, message.model));
        renderHistory();
      } catch (error) {
        status.textContent = error.message;
      }
    };
    return button;
  }));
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
  const prompt = input.value.trim();
  if (busy || (!prompt && !files.length)) return;
  busy = true;
  for (const key of ['send', 'new', 'attach', 'model']) byId(key).disabled = true;
  renderHistory();
  renderFiles();
  status.textContent = 'Running a local model…';
  try {
    const reply = await api('/api/chat', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: chatId, prompt, model: byId('model').value, files: await Promise.all(files.map(encode))}),
    });
    showMessage('user', (prompt || 'Describe or summarize the attachments.') +
      (files.length ? '\n\nAttachments: ' + files.map((file) => file.name).join(', ') : ''));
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
    for (const key of ['send', 'new', 'attach', 'model']) byId(key).disabled = false;
    renderHistory();
    renderFiles();
  }
};

api('/api/models').then((models) => {
  byId('connection').textContent = `Ollama connected · ${models.length} models`;
  byId('model-count').textContent = String(models.length);
  for (const model of models) {
    if (!/embed/i.test(model)) byId('model').add(new Option(model, model));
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
