/**
 * API Client — centralized fetch wrapper for all backend endpoints.
 * 
 * Every API call goes through this module. Handles URL construction,
 * error handling, and response parsing.
 * 
 * TASK-ID: TCS-FE-001
 */
const API = (() => {
    const BASE = 'http://localhost:8000/api';

    async function _fetch(path, options = {}) {
        try {
            const resp = await fetch(`${BASE}${path}`, {
                headers: { 'Content-Type': 'application/json', ...options.headers },
                ...options,
            });
            if (!resp.ok) {
                const err = await resp.json().catch(() => ({ detail: resp.statusText }));
                throw new Error(err.detail || `HTTP ${resp.status}`);
            }
            const contentType = resp.headers.get('content-type') || '';
            if (contentType.includes('text/html')) return resp.text();
            return resp.json();
        } catch (e) {
            console.error(`API Error [${path}]:`, e.message);
            throw e;
        }
    }

    return {
        // Health
        health: () => _fetch('/health'),
        config: () => _fetch('/config'),

        // Trades
        uploadTradeXML: (xmlContent) => {
            const form = new FormData();
            form.append('xml_content', xmlContent);
            return fetch(`${BASE}/trades/parse-preview`, { method: 'POST', body: form }).then(r => r.json());
        },
        uploadTradeJSON: (jsonStr) => {
            const form = new FormData();
            form.append('json_content', jsonStr);
            return fetch(`${BASE}/trades/parse-preview`, { method: 'POST', body: form }).then(r => r.json());
        },
        submitTrade: (xmlContent, jsonContent) => {
            const form = new FormData();
            if (xmlContent) form.append('xml_content', xmlContent);
            if (jsonContent) form.append('trade_json', jsonContent);
            form.append('source', xmlContent ? 'xml_upload' : 'manual');
            return fetch(`${BASE}/trades/upload`, { method: 'POST', body: form }).then(r => r.json());
        },
        listTrades: () => _fetch('/trades/'),
        getTrade: (id) => _fetch(`/trades/${id}`),

        // Templates
        retrieveTemplates: (tradeData) => _fetch('/templates/retrieve', {
            method: 'POST', body: JSON.stringify(tradeData),
        }),
        retrieveClauses: (tradeData) => _fetch('/templates/retrieve-clauses', {
            method: 'POST', body: JSON.stringify(tradeData),
        }),
        listTemplates: () => _fetch('/templates/'),
        listClauses: () => _fetch('/templates/clauses'),

        // Validation
        runValidation: (body) => _fetch('/validation/run', {
            method: 'POST', body: JSON.stringify(body),
        }),
        runDeterministic: (body) => _fetch('/validation/deterministic', {
            method: 'POST', body: JSON.stringify(body),
        }),

        // Generation
        previewDocument: (body) => _fetch('/generation/preview', {
            method: 'POST', body: JSON.stringify(body),
        }),
        exportDocument: (body) => _fetch('/generation/export', {
            method: 'POST', body: JSON.stringify(body),
        }),

        // Full Pipeline (Iteration 3)
        processTrade: (body) => _fetch('/trades/process', {
            method: 'POST', body: JSON.stringify(body),
        }),
    };
})();
