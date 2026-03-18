// State
let currentPage = 'chat';
let currentAgent = 'orchestrator';
let messages = [];
let agents = [];
let apiEndpoint = 'http://localhost:8000';

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    loadAgents();
    addWelcomeMessage();
    setupEventListeners();
});

// Setup event listeners
function setupEventListeners() {
    // Load settings from localStorage
    const savedEndpoint = localStorage.getItem('apiEndpoint');
    if (savedEndpoint) {
        apiEndpoint = savedEndpoint;
        document.getElementById('api-endpoint').value = apiEndpoint;
    }
    
    const savedAgent = localStorage.getItem('defaultAgent');
    if (savedAgent) {
        document.getElementById('default-agent').value = savedAgent;
    }
    
    const mockMode = localStorage.getItem('mockMode') === 'true';
    document.getElementById('mock-mode').checked = mockMode;
}

// Page navigation
function selectPage(page) {
    currentPage = page;
    
    // Update sidebar icons
    document.querySelectorAll('.sidebar-icon').forEach(icon => {
        icon.classList.remove('active');
    });
    document.getElementById(`sidebar-${page}`).classList.add('active');
    
    // Update page title
    const titles = {
        'chat': 'Chat',
        'agents': 'Agents',
        'history': 'History',
        'settings': 'Settings'
    };
    document.getElementById('page-title').textContent = titles[page];
    
    // Show/hide pages
    document.getElementById('chat-page').classList.add('hidden');
    document.getElementById('agents-page').classList.add('hidden');
    document.getElementById('history-page').classList.add('hidden');
    document.getElementById('settings-page').classList.add('hidden');
    
    document.getElementById(`${page}-page`).classList.remove('hidden');
    
    // Load page-specific data
    if (page === 'agents') {
        displayAgents();
    } else if (page === 'history') {
        loadHistory();
    }
}

// Agent selection
function selectAgent(agentId) {
    currentAgent = agentId;
    
    // Update tabs
    document.querySelectorAll('.agent-tab').forEach(tab => {
        tab.classList.remove('active');
    });
    document.getElementById(`agent-${agentId}`).classList.add('active');
    
    // Add system message
    addMessage('assistant', `Switched to ${getAgentName(agentId)} agent. How can I help you?`);
}

function getAgentName(agentId) {
    const names = {
        'orchestrator': 'Orchestrator',
        'code': 'Code',
        'infra': 'Infrastructure',
        'github': 'GitHub DevOps',  // Add this line
        'kubernetes': 'Kubernetes',
        'aws': 'AWS',
        'monitoring': 'Monitoring',
        'security': 'Security',
        'incident': 'Incident'
    };
    return names[agentId] || agentId;
}

// Message handling
function addMessage(role, content) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `flex ${role === 'user' ? 'justify-end' : 'justify-start'}`;
    
    const messageContent = document.createElement('div');
    messageContent.className = `message ${role}`;
    
    // Parse markdown-like syntax
    const formattedContent = formatMessage(content);
    messageContent.innerHTML = formattedContent;
    
    messageDiv.appendChild(messageContent);
    
    document.getElementById('chat-messages').appendChild(messageDiv);
    messageDiv.scrollIntoView({ behavior: 'smooth' });
}

function formatMessage(content) {
    if (!content) return '';
    
    // Handle code blocks with language specification
    content = content.replace(/```(\w+)?\n([\s\S]*?)```/g, (match, language, code) => {
        return `<pre><code class="language-${language || 'text'}">${escapeHtml(code.trim())}</code></pre>`;
    });
    
    // Handle inline code
    content = content.replace(/`([^`]+)`/g, '<code>$1</code>');
    
    // Handle bold text
    content = content.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    
    // Handle bullet points
    const lines = content.split('\n');
    let inList = false;
    let html = [];
    
    for (let line of lines) {
        if (line.trim().startsWith('•') || line.trim().startsWith('-')) {
            if (!inList) {
                html.push('<ul class="list-disc ml-4 my-2">');
                inList = true;
            }
            html.push(`<li>${line.substring(1).trim()}</li>`);
        } else {
            if (inList) {
                html.push('</ul>');
                inList = false;
            }
            if (line.trim()) {
                html.push(`<p class="mb-2">${escapeHtml(line)}</p>`);
            }
        }
    }
    
    if (inList) {
        html.push('</ul>');
    }
    
    return html.join('\n');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

async function sendMessage() {
    const input = document.getElementById('message-input');
    const message = input.value.trim();
    
    if (!message) return;
    
    // Clear input
    input.value = '';
    
    // Add user message
    addMessage('user', message);
    
    // Show typing indicator
    showTypingIndicator();
    
    try {
        const response = await fetch(`${apiEndpoint}/api/chat`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                message: message,
                agent: currentAgent,
                context: {
                    mockMode: document.getElementById('mock-mode').checked
                }
            })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        // Remove typing indicator
        removeTypingIndicator();
        
        if (data.success) {
            addMessage('assistant', data.response || JSON.stringify(data, null, 2));
        } else {
            addMessage('assistant', `Error: ${data.error || 'Unknown error occurred'}`);
        }
    } catch (error) {
        removeTypingIndicator();
        addMessage('assistant', `Error: ${error.message}`);
    }
}

function showTypingIndicator() {
    const indicator = document.createElement('div');
    indicator.id = 'typing-indicator';
    indicator.className = 'flex justify-start';
    indicator.innerHTML = `
        <div class="message assistant">
            <div class="typing-indicator">
                <span></span>
                <span></span>
                <span></span>
            </div>
        </div>
    `;
    document.getElementById('chat-messages').appendChild(indicator);
    indicator.scrollIntoView({ behavior: 'smooth' });
}

function removeTypingIndicator() {
    const indicator = document.getElementById('typing-indicator');
    if (indicator) {
        indicator.remove();
    }
}

function handleKeyPress(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
    }
}

function addWelcomeMessage() {
    addMessage('assistant', '👋 Welcome to the DevOps Agent Platform! I can help you with:\n\n' +
        '• **Code Agent** - Generate, review, and optimize code\n' +
        '• **Infrastructure Agent** - Terraform, CloudFormation\n' +
        '• **GitHub DevOps Agent** - Manage CI/CD, deployments, debug failures\n' +
        '• **Kubernetes Agent** - Deployments, troubleshooting\n' +
        '• **AWS Agent** - EC2, S3, Lambda, cost optimization\n' +
        '• **Monitoring Agent** - Metrics, alerts, dashboards\n' +
        '• **Security Agent** - Scanning, compliance\n' +
        '• **Incident Agent** - Response, RCA, playbooks\n\n' +
        'Select an agent above to get started!');
}

// Agents page
async function loadAgents() {
    try {
        const response = await fetch(`${apiEndpoint}/api/agents`);
        if (response.ok) {
            const data = await response.json();
            agents = data.agents;
            displayAgents();
        }
    } catch (error) {
        console.error('Failed to load agents:', error);
        // Use fallback data
        agents = [
            { id: 'orchestrator', name: 'Orchestrator', description: 'Main coordinator', capabilities: ['Delegation', 'Coordination'] },
            { id: 'code', name: 'Code', description: 'Code generation', capabilities: ['Generate', 'Review', 'Optimize'] },
            { id: 'infra', name: 'Infrastructure', description: 'IaC', capabilities: ['Terraform', 'CloudFormation'] },
            { id: 'kubernetes', name: 'Kubernetes', description: 'K8s management', capabilities: ['Deploy', 'Scale', 'Troubleshoot'] },
            { id: 'aws', name: 'AWS', description: 'AWS operations', capabilities: ['EC2', 'S3', 'Lambda'] },
            { id: 'monitoring', name: 'Monitoring', description: 'Observability', capabilities: ['Metrics', 'Alerts', 'Dashboards'] },
            { id: 'security', name: 'Security', description: 'Security', capabilities: ['Scan', 'Compliance', 'IAM'] },
            { id: 'incident', name: 'Incident', description: 'Incident response', capabilities: ['RCA', 'Playbooks', 'Reports'] }
        ];
    }
}

function displayAgents() {
    const grid = document.getElementById('agents-grid');
    if (!grid) return;
    
    grid.innerHTML = '';
    
    agents.forEach(agent => {
        const card = document.createElement('div');
        card.className = 'agent-card';
        card.onclick = () => {
            selectPage('chat');
            selectAgent(agent.id);
        };
        
        const icon = getAgentIcon(agent.id);
        
        card.innerHTML = `
            <div class="flex items-start space-x-3">
                <div class="agent-icon">${icon}</div>
                <div class="flex-1">
                    <h3 class="font-semibold text-lg">${agent.name}</h3>
                    <p class="text-sm text-gray-400 mt-1">${agent.description}</p>
                    <div class="flex flex-wrap gap-1 mt-2">
                        ${agent.capabilities.slice(0, 3).map(cap => 
                            `<span class="text-xs px-2 py-1 bg-gray-700 rounded-full">${cap}</span>`
                        ).join('')}
                    </div>
                </div>
            </div>
        `;
        
        grid.appendChild(card);
    });
}

function getAgentIcon(agentId) {
    const icons = {
        'orchestrator': '🎭',
        'code': '💻',
        'infra': '🏗️',
        'github': '🐙',  // GitHub octocat emoji
        'kubernetes': '⚓',
        'aws': '☁️',
        'monitoring': '📊',
        'security': '🔒',
        'incident': '🚨'
    };
    return icons[agentId] || '🤖';
}

// History page
function loadHistory() {
    // Mock history data
    const history = [
        { id: 1, title: 'Kubernetes deployment help', date: '2024-01-15', agent: 'kubernetes' },
        { id: 2, title: 'AWS cost optimization', date: '2024-01-14', agent: 'aws' },
        { id: 3, title: 'Security scan results', date: '2024-01-13', agent: 'security' }
    ];
    
    const list = document.getElementById('history-list');
    list.innerHTML = '';
    
    history.forEach(item => {
        const div = document.createElement('div');
        div.className = 'bg-gray-800 rounded-lg p-4 flex items-center justify-between hover:bg-gray-750 transition-colors cursor-pointer';
        div.innerHTML = `
            <div class="flex items-center space-x-3">
                <span class="text-2xl">${getAgentIcon(item.agent)}</span>
                <div>
                    <h3 class="font-semibold">${item.title}</h3>
                    <p class="text-sm text-gray-400">${item.date}</p>
                </div>
            </div>
            <i class="fas fa-chevron-right text-gray-500"></i>
        `;
        list.appendChild(div);
    });
}

// Settings
function refreshData() {
    // Save settings
    const apiEndpoint = document.getElementById('api-endpoint').value;
    localStorage.setItem('apiEndpoint', apiEndpoint);
    
    const defaultAgent = document.getElementById('default-agent').value;
    localStorage.setItem('defaultAgent', defaultAgent);
    
    const mockMode = document.getElementById('mock-mode').checked;
    localStorage.setItem('mockMode', mockMode);
    
    // Show notification
    showNotification('Settings saved');
}

function showNotification(message) {
    const notification = document.createElement('div');
    notification.className = 'fixed bottom-4 right-4 bg-green-600 text-white px-4 py-2 rounded-lg shadow-lg';
    notification.textContent = message;
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.remove();
    }, 3000);
}

// Add to frontend/static/js/app.js
function saveConversation() {
    const messages = document.querySelectorAll('.message');
    const history = [];
    
    messages.forEach(msg => {
        history.push({
            role: msg.classList.contains('user') ? 'user' : 'assistant',
            content: msg.textContent,
            timestamp: new Date().toISOString()
        });
    });
    
    localStorage.setItem('lastConversation', JSON.stringify(history));
    showNotification('Conversation saved');
}

function loadLastConversation() {
    const saved = localStorage.getItem('lastConversation');
    if (saved) {
        const history = JSON.parse(saved);
        document.getElementById('chat-messages').innerHTML = '';
        history.forEach(msg => {
            addMessage(msg.role, msg.content);
        });
        showNotification('Previous conversation loaded');
    }
}

function formatMessage(content) {
    if (!content) return '';
    
    // Handle code blocks first
    content = content.replace(/```(\w+)?\n([\s\S]*?)```/g, (match, language, code) => {
        const lang = language || 'text';
        return `<pre><code class="language-${lang}">${escapeHtml(code.trim())}</code></pre>`;
    });
    
    // Handle inline code (but not inside pre blocks)
    content = content.replace(/(?<!<pre><code[^>]*>)(`[^`]+`)(?!<\/code>)/g, (match) => {
        return `<code>${escapeHtml(match.slice(1, -1))}</code>`;
    });
    
    // Handle bold
    content = content.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    
    // Handle bullet points
    const lines = content.split('\n');
    let inList = false;
    let html = [];
    
    for (let line of lines) {
        if (line.trim().startsWith('•') || line.trim().startsWith('-')) {
            if (!inList) {
                html.push('<ul class="list-disc ml-4 my-2">');
                inList = true;
            }
            html.push(`<li>${line.substring(1).trim()}</li>`);
        } else {
            if (inList) {
                html.push('</ul>');
                inList = false;
            }
            if (line.trim()) {
                html.push(`<p class="mb-2">${escapeHtml(line)}</p>`);
            }
        }
    }
    
    if (inList) {
        html.push('</ul>');
    }
    
    return html.join('\n');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Make functions globally available
window.selectPage = selectPage;
window.selectAgent = selectAgent;
window.sendMessage = sendMessage;
window.handleKeyPress = handleKeyPress;
window.refreshData = refreshData;