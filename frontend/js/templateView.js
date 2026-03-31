/**
 * Template View Module — displays template retrieval and clause results.
 * TASK-ID: TCS-FE-004
 */
const TemplateView = (() => {
    let retrievedClauses = [];

    async function searchForTrade(tradeData) {
        const resultsDiv = document.getElementById('template-results');
        const clauseDiv = document.getElementById('clause-results');

        resultsDiv.innerHTML = '<div class="empty-state"><span class="loading"></span><p style="margin-top:12px">Searching templates...</p></div>';

        try {
            const [templateRes, clauseRes] = await Promise.all([
                API.retrieveTemplates(tradeData),
                API.retrieveClauses(tradeData),
            ]);

            renderTemplates(templateRes.results || [], resultsDiv);
            renderClauses(clauseRes.clauses || [], clauseDiv);
            retrievedClauses = clauseRes.clauses || [];
        } catch (e) {
            resultsDiv.innerHTML = `<div class="empty-state"><p>Error: ${e.message}</p></div>`;
        }
    }

    function renderTemplates(templates, container) {
        if (!templates.length) {
            container.innerHTML = '<div class="empty-state"><p>No matching templates found. Using clause-level assembly.</p></div>';
            return;
        }
        container.innerHTML = templates.map(r => {
            const t = r.template;
            return `<div class="template-card">
                <div style="display:flex;justify-content:space-between;align-items:center">
                    <div>
                        <div class="template-name">${t.name || 'Unnamed Template'}</div>
                        <div class="template-meta">${t.product_type} · ${t.jurisdiction} ${t.counterparty ? '· ' + t.counterparty : ''}</div>
                    </div>
                    <div class="template-score">${(r.combined_score * 100).toFixed(0)}%</div>
                </div>
                <div class="template-reasons">
                    ${(r.match_reasons || []).map(reason => `<span class="template-reason">${reason}</span>`).join('')}
                </div>
            </div>`;
        }).join('');
    }

    function renderClauses(clauses, container) {
        if (!clauses.length) {
            container.innerHTML = '<div class="empty-state"><p>No clauses retrieved</p></div>';
            return;
        }
        container.innerHTML = clauses.map(c => `
            <div class="clause-item">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
                    <span class="clause-title">${c.title || 'Untitled'}</span>
                    <span class="clause-type">${c.clause_type}</span>
                </div>
                <div class="clause-text">${c.text.length > 200 ? c.text.substring(0, 200) + '…' : c.text}</div>
            </div>
        `).join('');
    }

    function getClauses() { return retrievedClauses; }

    return { searchForTrade, getClauses };
})();
