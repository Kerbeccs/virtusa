/**
 * Validation View Module — renders dual validation results + risk scoring.
 * TASK-ID: TCS-FE-005
 */
const ValidationView = (() => {
    let lastReport = null;

    async function runWithTrade(tradeData) {
        const banner = document.getElementById('risk-banner');
        const detDiv = document.getElementById('det-results');
        const semDiv = document.getElementById('sem-results');

        detDiv.innerHTML = '<div class="empty-state"><span class="loading"></span><p style="margin-top:12px">Running validation...</p></div>';
        semDiv.innerHTML = '<div class="empty-state"><span class="loading"></span></div>';

        try {
            const result = await API.runValidation({ trade_data: tradeData });
            lastReport = result;
            renderRiskBanner(result, banner);
            renderDeterministic(result.deterministic, detDiv);
            renderSemantic(result.semantic, semDiv);
            updateBadges(result);
        } catch (e) {
            detDiv.innerHTML = `<div class="empty-state"><p>Error: ${e.message}</p></div>`;
        }
    }

    function renderRiskBanner(report, banner) {
        banner.style.display = 'flex';
        const level = report.risk.risk_level;
        banner.className = `risk-banner risk-${level}`;

        const circle = document.getElementById('risk-score-circle');
        const colors = { low: 'var(--emerald-500)', medium: 'var(--amber-500)', high: 'var(--rose-500)', critical: '#581c87' };
        circle.style.borderColor = colors[level] || 'var(--gray-300)';

        document.getElementById('risk-score-value').textContent = report.risk.final_score;
        document.getElementById('risk-score-value').style.color = colors[level];
        document.getElementById('risk-level-text').textContent = level.toUpperCase() + ' RISK';
        document.getElementById('risk-level-text').style.color = colors[level];
        document.getElementById('risk-recommendation').textContent = report.risk.recommendation;
    }

    function renderDeterministic(det, container) {
        if (!det || !det.checks || !det.checks.length) {
            container.innerHTML = '<div class="empty-state"><p>No checks run</p></div>';
            return;
        }
        container.innerHTML = det.checks.map(c => {
            const icon = c.passed ? '✓' : '✗';
            const cls = c.passed ? 'pass' : 'fail';
            return `<div class="check-item">
                <span class="check-icon ${cls}">${icon}</span>
                <span class="check-text">${c.message} <span class="check-id">${c.rule_id}</span></span>
            </div>`;
        }).join('');
    }

    function renderSemantic(sem, container) {
        if (!sem || !sem.deviations || !sem.deviations.length) {
            container.innerHTML = '<div class="empty-state"><p>No semantic comparisons available</p><p style="font-size:12px;margin-top:6px;color:var(--gray-400)">Upload template clauses alongside trade clauses to enable comparison</p></div>';
            return;
        }
        container.innerHTML = sem.deviations.map(d => {
            const riskCls = d.is_high_risk ? 'high-risk' : d.is_deviation ? 'medium-risk' : '';
            const scoreColor = d.similarity_score >= 0.85 ? 'var(--emerald-500)' :
                               d.similarity_score >= 0.70 ? 'var(--amber-500)' : 'var(--rose-500)';
            return `<div class="deviation-item ${riskCls}">
                <div class="deviation-header">
                    <span class="deviation-type">${d.clause_type}</span>
                    <span class="deviation-score" style="color:${scoreColor}">${(d.similarity_score * 100).toFixed(1)}% similarity</span>
                </div>
                <div class="deviation-texts">
                    <div class="deviation-text-block">
                        <div class="deviation-label">Template</div>
                        ${d.template_clause}
                    </div>
                    <div class="deviation-text-block">
                        <div class="deviation-label">Trade</div>
                        ${d.trade_clause}
                    </div>
                </div>
                ${d.explanation ? `<p style="font-size:12px;color:var(--gray-500);margin-top:8px">${d.explanation}</p>` : ''}
            </div>`;
        }).join('');
    }

    function updateBadges(report) {
        const detBadge = document.getElementById('det-badge');
        const semBadge = document.getElementById('sem-badge');

        const detStatus = report.deterministic.status;
        detBadge.textContent = `${report.deterministic.passed_checks}/${report.deterministic.total_checks}`;
        detBadge.className = `badge badge-${detStatus}`;

        semBadge.textContent = report.semantic.deviations_found > 0 ?
            `${report.semantic.deviations_found} deviations` : 'Clean';
        semBadge.className = `badge badge-${report.semantic.status}`;
    }

    function getLastReport() { return lastReport; }

    return { runWithTrade, getLastReport };
})();
