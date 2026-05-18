/**
 * Star Medical AI — Frontend Application
 */
(function () {
'use strict';

var DEBUG = true;
function log() { if (DEBUG) console.log.apply(console, arguments); }

// ═══════════════════════════════════════════════════════════════
// Particle Background
// ═══════════════════════════════════════════════════════════════

var ParticleNetwork = (function () {
  function ParticleNetwork(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.particles = [];
    this.maxParticles = 75;
    this.connectDistance = 140;
    this.resize();
    this.init();
    window.addEventListener('resize', this.resize.bind(this));
  }

  ParticleNetwork.prototype.resize = function () {
    this.canvas.width = window.innerWidth;
    this.canvas.height = window.innerHeight;
  };

  ParticleNetwork.prototype.init = function () {
    this.particles = [];
    var area = this.canvas.width * this.canvas.height;
    var count = Math.min(this.maxParticles, Math.floor(area / 14000));
    for (var i = 0; i < count; i++) {
      this.particles.push({
        x: Math.random() * this.canvas.width,
        y: Math.random() * this.canvas.height,
        vx: (Math.random() - 0.5) * 0.25,
        vy: (Math.random() - 0.5) * 0.25,
        r: Math.random() * 2.2 + 0.8,
        opacity: Math.random() * 0.35 + 0.08,
        pulsePhase: Math.random() * Math.PI * 2,
      });
    }
  };

  ParticleNetwork.prototype.draw = function () {
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    var p = this.particles;
    var now = Date.now() / 3000;

    for (var i = 0; i < p.length; i++) {
      p[i].x += p[i].vx;
      p[i].y += p[i].vy;
      if (p[i].x < 0) { p[i].x = 0; p[i].vx *= -1; }
      if (p[i].x > this.canvas.width) { p[i].x = this.canvas.width; p[i].vx *= -1; }
      if (p[i].y < 0) { p[i].y = 0; p[i].vy *= -1; }
      if (p[i].y > this.canvas.height) { p[i].y = this.canvas.height; p[i].vy *= -1; }

      var pulse = 1 + Math.sin(now + p[i].pulsePhase) * 0.3;
      var r = p[i].r * pulse;
      var alpha = p[i].opacity * pulse;

      this.ctx.beginPath();
      this.ctx.arc(p[i].x, p[i].y, r + 3, 0, Math.PI * 2);
      this.ctx.fillStyle = 'rgba(6, 182, 212, ' + (alpha * 0.25) + ')';
      this.ctx.fill();

      this.ctx.beginPath();
      this.ctx.arc(p[i].x, p[i].y, r, 0, Math.PI * 2);
      this.ctx.fillStyle = 'rgba(13, 148, 136, ' + alpha + ')';
      this.ctx.fill();
    }

    for (var i2 = 0; i2 < p.length; i2++) {
      for (var j = i2 + 1; j < p.length; j++) {
        var dx = p[i2].x - p[j].x;
        var dy = p[i2].y - p[j].y;
        var dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < this.connectDistance) {
          var alpha2 = (1 - dist / this.connectDistance) * 0.1;
          this.ctx.beginPath();
          this.ctx.moveTo(p[i2].x, p[i2].y);
          this.ctx.lineTo(p[j].x, p[j].y);
          this.ctx.strokeStyle = 'rgba(13, 148, 136, ' + alpha2 + ')';
          this.ctx.lineWidth = 0.5;
          this.ctx.stroke();
        }
      }
    }
    var self = this;
    requestAnimationFrame(function () { self.draw(); });
  };

  return ParticleNetwork;
})();

// ═══════════════════════════════════════════════════════════════
// WebSocket Chat Application
// ═══════════════════════════════════════════════════════════════

var StarChat = (function () {

  function $(id) { return document.getElementById(id); }

  function StarChat() {
    this.ws = null;
    this.reconnectTimer = null;
    this.reconnectDelay = 1000;
    this.maxReconnectDelay = 15000;
    this.pendingConfirm = null;
    this.isStreaming = false;
    this.streamingBuffer = '';
    this.connectAttempts = 0;
    this.streamingTimeout = null;

    // DOM refs
    this.chatMessages = $('chatMessages');
    this.chatContainer = $('chatContainer');
    this.streamingIndicator = $('streamingIndicator');
    this.streamingText = $('streamingText');
    this.userInput = $('userInput');
    this.sendBtn = $('sendBtn');
    this.confirmModal = $('confirmModal');
    this.sidebar = $('sidebar');
    this.statusDot = $('statusDot');
    this.scrollBtn = $('scrollDownBtn');

    // Save original send button HTML for restore after streaming
    this.sendBtnOriginal = this.sendBtn ? this.sendBtn.innerHTML : '';

    log('StarChat: DOM refs acquired');

    this.initParticles();
    this.initWebSocket();
    this.initEvents();
    this.initScrollDetection();
  }

  // ── Particles ──────────────────────────────────────────

  StarChat.prototype.initParticles = function () {
    try {
      var canvas = $('particleCanvas');
      if (canvas) {
        var network = new ParticleNetwork(canvas);
        network.draw();
        log('Particles: started');
      }
    } catch (e) {
      log('Particles: error', e);
    }
  };

  // ── WebSocket ──────────────────────────────────────────

  StarChat.prototype.initWebSocket = function () {
    var protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
    var wsUrl = protocol + '//' + location.host + '/ws';
    log('WebSocket: connecting to', wsUrl);

    this.setStatus('connecting');
    var self = this;

    try {
      this.ws = new WebSocket(wsUrl);

      this.ws.onopen = function () {
        log('WebSocket: OPEN');
        self.connectAttempts = 0;
        self.reconnectDelay = 1000;
        self.setStatus('connected');
      };

      this.ws.onmessage = function (event) {
        try {
          var data = JSON.parse(event.data);
          log('WS ←', data.type, data.type === 'token' ? '(' + (data.content || '').length + ' chars)' : '');
          self.handleMessage(data);
        } catch (e) {
          log('WS parse error:', e);
        }
      };

      this.ws.onclose = function (event) {
        log('WebSocket: CLOSE code=' + event.code + ' wasClean=' + event.wasClean);
        self.setStatus('disconnected');
        // Re-enable input if connection drops during streaming
        if (self.isStreaming) {
          self.resetUIState();
        }
        if (!event.wasClean) {
          self.scheduleReconnect();
        }
      };

      this.ws.onerror = function (e) {
        log('WebSocket: ERROR');
        self.setStatus('disconnected');
      };
    } catch (e) {
      log('WebSocket: constructor error', e);
      this.setStatus('disconnected');
      this.scheduleReconnect();
    }
  };

  StarChat.prototype.scheduleReconnect = function () {
    if (this.reconnectTimer) return;
    this.connectAttempts++;
    var delay = Math.min(this.reconnectDelay * Math.pow(1.3, this.connectAttempts), this.maxReconnectDelay);
    log('WebSocket: reconnect in', Math.round(delay), 'ms (attempt', this.connectAttempts + ')');
    var self = this;
    this.reconnectTimer = setTimeout(function () {
      self.reconnectTimer = null;
      self.initWebSocket();
    }, delay);
  };

  StarChat.prototype.setStatus = function (status) {
    var dot = this.statusDot;
    if (!dot) return;
    dot.classList.remove('disconnected');

    var connText = $('sidConn');
    var banner = $('connectionBanner');

    switch (status) {
      case 'connected':
        if (connText) { connText.textContent = '已连接'; connText.style.color = ''; }
        if (banner) banner.style.display = 'none';
        break;
      case 'connecting':
        if (connText) { connText.textContent = '连接中…'; connText.style.color = ''; }
        break;
      case 'disconnected':
        dot.classList.add('disconnected');
        if (connText) { connText.textContent = '已断开'; connText.style.color = '#ef4444'; }
        if (banner) banner.style.display = 'flex';
        break;
    }
  };

  StarChat.prototype.send = function (data) {
    log('WS →', data.type);
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      log('WS send FAILED: readyState=' + (this.ws ? this.ws.readyState : 'null'));
      this.setStatus('disconnected');
      this.scheduleReconnect();
      return false;
    }
    this.ws.send(JSON.stringify(data));
    return true;
  };

  // ── Message Handler ────────────────────────────────────

  StarChat.prototype.handleMessage = function (data) {
    switch (data.type) {
      case 'status':
        this.updateSidebarStatus(data);
        break;
      case 'user_message':
        this.addUserMessage(data.content);
        break;
      case 'token':
        this.showStreaming();
        this.streamingBuffer += data.content;
        this.streamingText.textContent = this.streamingBuffer;
        this.scrollToBottom(true);
        break;
      case 'tool_call':
        this.addToolCall(data.content);
        break;
      case 'done':
        this.finishStreaming();
        break;
      case 'error':
        this.addErrorMessage(data.content);
        this.finishStreaming();
        break;
      case 'confirm_required':
        this.showConfirmModal(data);
        break;
      case 'command_result':
        log('CMD result:', data.command, '→', (data.result || '').substring(0, 80));
        this.addCommandResult(data.command, data.result);
        break;
      case 'pong':
        break;
      default:
        log('WS unknown msg type:', data.type);
    }
  };

  // ── UI Updates ─────────────────────────────────────────

  StarChat.prototype.updateSidebarStatus = function (data) {
    var setText = function (id, val) { var el = $(id); if (el) el.textContent = val != null ? val : '—'; };
    setText('sidSession', data.session_id);
    setText('sidModel', data.model);
    setText('sidMemory', data.memory_count);
    setText('badgeProvider', data.provider);
    setText('badgeModel', data.model);

    var skillsList = $('skillsList');
    if (skillsList) {
      if (data.skills && data.skills.length > 0) {
        skillsList.innerHTML = data.skills.map(function (s) {
          return '<div class="skill-item">' + StarChat.escapeHtml(s) + '</div>';
        }).join('');
      } else {
        skillsList.innerHTML = '<div class="skill-item muted">无</div>';
      }
    }
  };

  StarChat.prototype.addUserMessage = function (content) {
    var div = document.createElement('div');
    div.className = 'msg-user';
    div.innerHTML = '<div class="bubble">' + this.renderContent(content) + '</div>';
    this.appendToChat(div);
    log('UI: added user message');
  };

  StarChat.prototype.addAssistantMessage = function (content) {
    if (!content || !content.trim()) return;
    var div = document.createElement('div');
    div.className = 'msg-assistant';
    div.innerHTML =
      '<div class="assistant-avatar">' +
        '<div class="mini-cross"><span></span><span></span></div>' +
      '</div>' +
      '<div class="bubble">' + this.renderContent(content) + '</div>';
    this.appendToChat(div);
    log('UI: added assistant message (' + content.length + ' chars)');
  };

  StarChat.prototype.addToolCall = function (content) {
    var div = document.createElement('div');
    div.className = 'msg-tool';
    div.innerHTML = '<div class="tool-badge"><span class="tool-dot"></span>' + StarChat.escapeHtml(content) + '</div>';
    this.appendToChat(div);
  };

  StarChat.prototype.addErrorMessage = function (content) {
    var div = document.createElement('div');
    div.className = 'msg-system';
    div.innerHTML = '<span class="system-info" style="color:#ef4444;border-color:rgba(239,68,68,0.2)">错误: ' + StarChat.escapeHtml(content) + '</span>';
    this.appendToChat(div);
  };

  StarChat.prototype.addCommandResult = function (cmd, result) {
    var div = document.createElement('div');
    div.className = 'msg-command';
    div.innerHTML = '<div class="command-result"><strong>' + StarChat.escapeHtml(cmd) + '</strong>\n' + StarChat.escapeHtml(result) + '</div>';
    this.appendToChat(div);
  };

  StarChat.prototype.showStreaming = function () {
    if (!this.isStreaming) {
      this.isStreaming = true;
      this.streamingIndicator.style.display = 'flex';
      this.streamingText.textContent = '';
      this.streamingBuffer = '';
      log('Streaming: started');
    }
  };

  StarChat.prototype.finishStreaming = function () {
    var content = this.streamingBuffer;
    this.isStreaming = false;
    this.streamingBuffer = '';
    this.streamingIndicator.style.display = 'none';
    this.streamingText.textContent = '';
    if (this.streamingTimeout) {
      clearTimeout(this.streamingTimeout);
      this.streamingTimeout = null;
    }
    if (this.sendBtn) {
      this.sendBtn.disabled = false;
      this.sendBtn.innerHTML = this.sendBtnOriginal;
    }
    if (this.userInput) {
      this.userInput.disabled = false;
      this.userInput.focus();
    }
    log('Streaming: finished (' + content.length + ' chars)');
    if (content && content.trim()) {
      this.addAssistantMessage(content);
    }
  };

  StarChat.prototype.resetUIState = function () {
    // Reset UI when connection drops during streaming
    this.isStreaming = false;
    this.streamingBuffer = '';
    this.streamingIndicator.style.display = 'none';
    this.streamingText.textContent = '';
    if (this.streamingTimeout) {
      clearTimeout(this.streamingTimeout);
      this.streamingTimeout = null;
    }
    if (this.sendBtn) {
      this.sendBtn.disabled = false;
      this.sendBtn.innerHTML = this.sendBtnOriginal;
    }
    if (this.userInput) {
      this.userInput.disabled = false;
    }
    log('UI: state reset after disconnect');
  };

  StarChat.prototype.startStreamingTimeout = function () {
    var self = this;
    if (this.streamingTimeout) clearTimeout(this.streamingTimeout);
    this.streamingTimeout = setTimeout(function () {
      log('Streaming: TIMEOUT — resetting UI');
      self.resetUIState();
      self.addSystemMessage('响应超时 — 请重试或检查连接');
    }, 60000);
  };

  StarChat.prototype.addSystemMessage = function (text) {
    var div = document.createElement('div');
    div.className = 'msg-system';
    div.innerHTML = '<span class="system-info" style="color:#ef4444;border-color:rgba(239,68,68,0.2)">' + StarChat.escapeHtml(text) + '</span>';
    this.appendToChat(div);
  };

  StarChat.prototype.appendToChat = function (element) {
    if (!this.chatMessages) return;
    this.chatMessages.appendChild(element);
    this.scrollToBottom(true);
  };

  // ── Smart Scrolling ────────────────────────────────────

  StarChat.prototype.isNearBottom = function () {
    var ct = this.chatContainer;
    if (!ct) return true;
    return ct.scrollHeight - ct.scrollTop - ct.clientHeight < 80;
  };

  StarChat.prototype.scrollToBottom = function (force) {
    var ct = this.chatContainer;
    if (!ct) return;
    if (force || this.isNearBottom()) {
      ct.scrollTop = ct.scrollHeight;
    }
  };

  StarChat.prototype.initScrollDetection = function () {
    var ct = this.chatContainer;
    var self = this;
    if (!ct) return;
    ct.addEventListener('scroll', function () {
      if (self.scrollBtn) {
        self.scrollBtn.style.display = self.isNearBottom() ? 'none' : 'flex';
      }
    });
  };

  // ── Content Rendering ──────────────────────────────────

  StarChat.prototype.renderContent = function (text) {
    var html = StarChat.escapeHtml(text);
    html = html.replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>');
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\n/g, '<br>');
    return html;
  };

  StarChat.escapeHtml = function (str) {
    if (!str) return '';
    var div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  };

  // ── Send Message ───────────────────────────────────────

  StarChat.prototype.sendMessage = function () {
    if (!this.userInput) return;
    var text = this.userInput.value.trim();
    if (!text) return;
    if (this.isStreaming) {
      log('send blocked: already streaming');
      return;
    }

    log('sendMessage:', text.substring(0, 100));

    if (text.charAt(0) === '/') {
      if (!this.send({ type: 'command', command: text })) {
        this.addSystemMessage('未能发送命令 — 连接已断开，正在尝试重连…');
        return;
      }
    } else {
      if (!this.send({ type: 'chat', message: text })) {
        this.addSystemMessage('未能发送消息 — 连接已断开，正在尝试重连…');
        return;
      }
      // Disable input while waiting for response
      if (this.sendBtn) {
        this.sendBtn.disabled = true;
        this.sendBtn.textContent = '…';
      }
      if (this.userInput) this.userInput.disabled = true;
      // Start a streaming timeout (60s) in case done never arrives
      this.startStreamingTimeout();
    }

    this.userInput.value = '';
    this.userInput.style.height = 'auto';
  };

  // ── Confirm Modal ──────────────────────────────────────

  StarChat.prototype.showConfirmModal = function (data) {
    this.pendingConfirm = data.confirm_id;
    var skillEl = $('confirmSkill');
    var permsEl = $('confirmPerms');
    if (skillEl) skillEl.textContent = data.skill;
    if (permsEl) permsEl.textContent = (data.permissions || []).join(', ');
    if (this.confirmModal) this.confirmModal.style.display = 'flex';
  };

  StarChat.prototype.respondConfirm = function (approved) {
    if (!this.pendingConfirm) return;
    this.send({
      type: 'confirm_response',
      confirm_id: this.pendingConfirm,
      approved: approved,
    });
    this.pendingConfirm = null;
    if (this.confirmModal) this.confirmModal.style.display = 'none';
  };

  // ── Events ─────────────────────────────────────────────

  StarChat.prototype.initEvents = function () {
    var self = this;

    if (this.sendBtn) {
      this.sendBtn.addEventListener('click', function () { self.sendMessage(); });
    }

    if (this.userInput) {
      this.userInput.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          self.sendMessage();
        }
      });

      this.userInput.addEventListener('input', function () {
        self.userInput.style.height = 'auto';
        self.userInput.style.height = Math.min(self.userInput.scrollHeight, 150) + 'px';
      });
    }

    var btnApprove = $('btnApprove');
    var btnReject = $('btnReject');
    if (btnApprove) btnApprove.addEventListener('click', function () { self.respondConfirm(true); });
    if (btnReject) btnReject.addEventListener('click', function () { self.respondConfirm(false); });

    if (this.confirmModal) {
      this.confirmModal.addEventListener('click', function (e) {
        if (e.target === self.confirmModal) self.respondConfirm(false);
      });
    }

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && self.pendingConfirm) {
        self.respondConfirm(false);
      }
    });

    var sidebarToggle = $('sidebarToggle');
    if (sidebarToggle && this.sidebar) {
      sidebarToggle.addEventListener('click', function () {
        self.sidebar.classList.toggle('collapsed');
        self.sidebar.classList.toggle('mobile-open');
      });
    }

    var actionBtns = document.querySelectorAll('.action-btn');
    for (var i = 0; i < actionBtns.length; i++) {
      (function (cmd) {
        actionBtns[i].addEventListener('click', function () {
          log('action-btn:', cmd);
          self.send({ type: 'command', command: cmd });
        });
      })(actionBtns[i].dataset.cmd);
    }

    if (this.scrollBtn) {
      this.scrollBtn.addEventListener('click', function () { self.scrollToBottom(true); });
    }

    var reconnectBtn = $('reconnectBtn');
    if (reconnectBtn) {
      reconnectBtn.addEventListener('click', function () {
        self.connectAttempts = 0;
        self.reconnectDelay = 500;
        self.initWebSocket();
      });
    }

    log('Events: initialized');
  };

  return StarChat;
})();

// ── Boot ──────────────────────────────────────────────────

function boot() {
  log('Boot: DOM ready, creating StarChat');
  window.starChat = new StarChat();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot);
} else {
  boot();
}

})();
