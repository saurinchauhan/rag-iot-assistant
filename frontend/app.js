function chatApp() {
  return {
    question: '',
    messages: [],
    loading: false,
    useStream: true,
    k: 5,
    sourceFilter: '',
    health: 'unknown',
    healthText: 'checking...',
    _nextId: 0,

    async init() {
      try {
        const r = await fetch('/health');
        const d = await r.json();
        this.health = d.status === 'ok' ? 'ready' : 'error';
        this.healthText = d.status === 'ok' ? 'ready' : 'degraded';
      } catch {
        this.health = 'error';
        this.healthText = 'offline';
      }
    },

    async send() {
      const q = this.question.trim();
      if (!q || this.loading) return;

      this._push({ role: 'user', html: this.escape(q) });
      this.question = '';
      this.loading = true;

      try {
        if (this.useStream) {
          await this._sendStream(q);
        } else {
          await this._sendBlocking(q);
        }
      } finally {
        this.loading = false;
        this.$nextTick(() => this._scrollBottom());
      }
    },

    async _sendStream(q) {
      const msgId = this._push({ role: 'assistant', html: '', citations: [] });

      const resp = await fetch('/api/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q, k: this.k, stream: true, source_filter: this.sourceFilter || null }),
      });

      if (!resp.ok) {
        this._setHtml(msgId, '<em>Error ' + resp.status + ': ' + this.escape(await resp.text()) + '</em>');
        return;
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = '';
      let full = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buf += decoder.decode(value, { stream: true });
        const lines = buf.split('\n');
        buf = lines.pop();

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          let payload;
          try { payload = JSON.parse(line.slice(6)); } catch { continue; }

          if (payload.done) {
            const msg = this.messages.find(m => m.id === msgId);
            if (msg) msg.citations = payload.citations || [];
          } else if (payload.token) {
            full += payload.token;
            this._setHtml(msgId, this.escape(full));
            this._scrollBottom();
          }
        }
      }
    },

    async _sendBlocking(q) {
      const resp = await fetch('/api/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q, k: this.k, stream: false, source_filter: this.sourceFilter || null }),
      });

      if (!resp.ok) {
        this._push({ role: 'assistant', html: '<em>Error ' + resp.status + '</em>', citations: [] });
        return;
      }

      const d = await resp.json();
      this._push({
        role: 'assistant',
        html: this.escape(d.answer || ''),
        citations: d.citations || [],
      });
    },

    // ── Helpers ───────────────────────────────────────────────────────────────

    _push(msg) {
      const id = this._nextId++;
      this.messages.push({ id, citations: [], ...msg });
      return id;
    },

    _setHtml(id, html) {
      const msg = this.messages.find(m => m.id === id);
      if (msg) msg.html = html;
    },

    escape(text) {
      return String(text)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;')
        .replace(/\n/g, '<br>');
    },

    _scrollBottom() {
      const el = document.getElementById('messages');
      if (el) el.scrollTop = el.scrollHeight;
    },
  };
}
