/**
 * App Module — SPA router and global state management.
 * TASK-ID: TCS-FE-007
 */
const App = (() => {
    let currentTrade = null;

    function init() {
        // Initialize modules
        TradeInput.init();
        DocumentPreview.init();

        // Navigation
        document.querySelectorAll('.nav-link').forEach(link => {
            link.addEventListener('click', (e) => {
                e.preventDefault();
                navigateTo(link.dataset.page);
            });
        });

        // Hash-based routing
        window.addEventListener('hashchange', () => {
            const page = location.hash.replace('#', '') || 'dashboard';
            navigateTo(page, false);
        });

        // Initial page
        const initialPage = location.hash.replace('#', '') || 'dashboard';
        navigateTo(initialPage, false);

        // Load dashboard
        Dashboard.load();

        console.log('Trade Confirmation System initialized');
    }

    function navigateTo(page, updateHash = true) {
        // Update nav active states
        document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));
        const activeLink = document.querySelector(`.nav-link[data-page="${page}"]`);
        if (activeLink) activeLink.classList.add('active');

        // Show page
        document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
        const target = document.getElementById(`page-${page}`);
        if (target) target.classList.add('active');

        // Update hash
        if (updateHash) location.hash = page;

        // Page-specific loading
        if (page === 'dashboard') Dashboard.load();
    }

    function toast(message, type = 'info') {
        const el = document.createElement('div');
        el.className = `toast toast-${type}`;
        el.textContent = message;
        document.body.appendChild(el);
        setTimeout(() => el.remove(), 3500);
    }

    function setCurrentTrade(trade) { currentTrade = trade; }
    function getCurrentTrade() { return currentTrade; }

    // Boot
    document.addEventListener('DOMContentLoaded', init);

    return { navigateTo, toast, setCurrentTrade, getCurrentTrade };
})();
