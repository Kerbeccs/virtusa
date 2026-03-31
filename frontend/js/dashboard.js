/**
 * Dashboard Module — overview stats and recent activity.
 * TASK-ID: TCS-FE-002
 */
const Dashboard = (() => {
    async function load() {
        try {
            const data = await API.listTrades();
            const trades = data.trades || [];

            document.getElementById('stat-total-trades').textContent = trades.length;

            const validated = trades.filter(t => t.status === 'validated' || t.status === 'confirmed').length;
            const pending = trades.filter(t => t.status === 'pending' || t.status === 'parsed').length;
            const highRisk = trades.filter(t => t.status === 'rejected').length;

            document.getElementById('stat-validated').textContent = validated;
            document.getElementById('stat-pending').textContent = pending;
            document.getElementById('stat-high-risk').textContent = highRisk;

            renderRecentTrades(trades.slice(0, 10));
        } catch (e) {
            console.log('Dashboard: Backend not connected yet —', e.message);
        }
    }

    function renderRecentTrades(trades) {
        const tbody = document.getElementById('recent-trades-body');
        if (!trades.length) {
            tbody.innerHTML = '<tr class="empty-row"><td colspan="5">No trades yet — upload your first trade to get started</td></tr>';
            return;
        }
        tbody.innerHTML = trades.map(t => {
            const tj = t.trade_json || {};
            const statusClass = t.status === 'validated' ? 'status-passed' :
                                t.status === 'rejected' ? 'status-failed' : 'status-pending';
            return `<tr>
                <td style="font-family:'JetBrains Mono',monospace;font-size:12px;color:var(--indigo-500)">${tj.trade_id || t.trade_id || '—'}</td>
                <td>${tj.product_type || '—'}</td>
                <td>${tj.notional ? Number(tj.notional.amount).toLocaleString() + ' ' + tj.notional.currency : '—'}</td>
                <td><span class="${statusClass}">${t.status || '—'}</span></td>
                <td style="color:var(--gray-400)">${t.created_at ? new Date(t.created_at).toLocaleDateString() : '—'}</td>
            </tr>`;
        }).join('');
    }

    return { load };
})();
