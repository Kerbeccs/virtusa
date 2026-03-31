/**
 * Document Preview Module — generates and displays confirmation documents.
 * TASK-ID: TCS-FE-006
 */
const DocumentPreview = (() => {
    async function generate() {
        const trade = App.getCurrentTrade();
        if (!trade) return App.toast('No trade data — process a trade first', 'error');

        const preview = document.getElementById('document-preview');
        preview.innerHTML = '<div class="empty-state"><span class="loading"></span><p style="margin-top:12px">Generating confirmation...</p></div>';

        try {
            const clauses = TemplateView.getClauses() || [];
            const html = await API.previewDocument({
                trade_data: trade,
                clauses: clauses,
                run_validation: true,
                is_draft: true,
            });

            // Render in iframe for isolation
            const iframe = document.createElement('iframe');
            preview.innerHTML = '';
            preview.appendChild(iframe);
            iframe.srcdoc = html;
            iframe.style.width = '100%';
            iframe.style.height = '700px';
            iframe.style.border = 'none';

            App.toast('Document generated', 'success');
        } catch (e) {
            preview.innerHTML = `<div class="empty-state"><p>Error: ${e.message}</p></div>`;
        }
    }

    function exportHtml() {
        const iframe = document.querySelector('#document-preview iframe');
        if (!iframe || !iframe.srcdoc) return App.toast('Generate a document first', 'error');

        const blob = new Blob([iframe.srcdoc], { type: 'text/html' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `trade_confirmation_${Date.now()}.html`;
        a.click();
        URL.revokeObjectURL(url);
        App.toast('HTML exported', 'success');
    }

    function init() {
        document.getElementById('btn-generate-doc').addEventListener('click', generate);
        document.getElementById('btn-export-html').addEventListener('click', exportHtml);
    }

    return { init, generate };
})();
