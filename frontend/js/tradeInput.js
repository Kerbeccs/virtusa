/**
 * Trade Input Module — handles XML upload, JSON input, and form entry.
 * TASK-ID: TCS-FE-003
 */
const TradeInput = (() => {
    let currentTradeData = null;
    let currentXmlContent = null;

    function init() {
        // Tab switching
        document.querySelectorAll('#input-tabs .tab').forEach(tab => {
            tab.addEventListener('click', () => {
                document.querySelectorAll('#input-tabs .tab').forEach(t => t.classList.remove('active'));
                document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                tab.classList.add('active');
                document.getElementById(`tab-content-${tab.dataset.tab}`).classList.add('active');
            });
        });

        // XML Upload
        const dropZone = document.getElementById('xml-drop-zone');
        const fileInput = document.getElementById('xml-file-input');

        dropZone.addEventListener('click', () => fileInput.click());
        dropZone.addEventListener('dragover', (e) => { e.preventDefault(); dropZone.classList.add('dragover'); });
        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            const file = e.dataTransfer.files[0];
            if (file) readXmlFile(file);
        });
        fileInput.addEventListener('change', () => {
            if (fileInput.files[0]) readXmlFile(fileInput.files[0]);
        });

        // Parse buttons
        document.getElementById('btn-parse-xml').addEventListener('click', parseXml);
        document.getElementById('btn-parse-json').addEventListener('click', parseJson);

        // Form submit
        document.getElementById('trade-form').addEventListener('submit', (e) => {
            e.preventDefault();
            parseForm();
        });

        // Proceed buttons
        document.getElementById('btn-proceed-validate').addEventListener('click', () => {
            if (currentTradeData) {
                App.setCurrentTrade(currentTradeData);
                App.navigateTo('validation');
                ValidationView.runWithTrade(currentTradeData);
            }
        });
        document.getElementById('btn-proceed-template').addEventListener('click', () => {
            if (currentTradeData) {
                App.setCurrentTrade(currentTradeData);
                App.navigateTo('templates');
                TemplateView.searchForTrade(currentTradeData);
            }
        });

        // Full Pipeline button (Iteration 3)
        document.getElementById('btn-process-full').addEventListener('click', () => {
            if (currentTradeData) {
                processFullPipeline(currentTradeData);
            } else {
                App.toast('Parse a trade first', 'error');
            }
        });
    }

    async function processFullPipeline(tradeData) {
        App.setCurrentTrade(tradeData);
        App.toast('Running full pipeline: Template → Validate → Generate...', 'info');

        const btn = document.getElementById('btn-process-full');
        btn.disabled = true;
        btn.textContent = '⏳ Processing...';

        try {
            const result = await API.processTrade({ trade_data: tradeData });

            if (result.status !== 'success') {
                throw new Error(result.detail || 'Pipeline failed');
            }

            // Show pipeline summary toast
            const summary = result.pipeline_summary;
            App.toast(
                `✅ Pipeline complete — ${summary.templates_matched} templates, ` +
                `${summary.clauses_assembled} clauses, Risk: ${summary.risk_level} (${summary.risk_score})`,
                summary.risk_level === 'low' ? 'success' : 'info'
            );

            // Populate Templates page
            const templateResults = document.getElementById('template-results');
            if (result.templates && result.templates.results) {
                const templates = result.templates.results;
                templateResults.innerHTML = templates.map(r => {
                    const t = r.template;
                    const graphPct = (r.graph_score * 100).toFixed(0);
                    const vectorPct = (r.vector_score * 100).toFixed(0);
                    const combinedPct = (r.combined_score * 100).toFixed(0);
                    return `<div class="template-card">
                        <div style="display:flex;justify-content:space-between;align-items:center">
                            <div>
                                <div class="template-name">${t.name || 'Unnamed Template'}</div>
                                <div class="template-meta">${t.product_type} · ${t.jurisdiction} ${t.counterparty ? '· ' + t.counterparty : ''}</div>
                            </div>
                            <div class="template-score">${combinedPct}%</div>
                        </div>
                        <div class="template-reasons">
                            <span class="template-reason">Graph: ${graphPct}%</span>
                            <span class="template-reason">Vector: ${vectorPct}%</span>
                            ${(r.match_reasons || []).map(reason => `<span class="template-reason">${reason}</span>`).join('')}
                        </div>
                    </div>`;
                }).join('');
            }

            // Populate Validation page
            if (result.validation) {
                ValidationView.runWithTrade(tradeData); // re-run to populate UI properly
            }

            // Populate Document page with the generated HTML
            if (result.document_html) {
                const preview = document.getElementById('document-preview');
                const iframe = document.createElement('iframe');
                preview.innerHTML = '';
                preview.appendChild(iframe);
                iframe.srcdoc = result.document_html;
                iframe.style.width = '100%';
                iframe.style.height = '700px';
                iframe.style.border = 'none';
            }

            // Navigate to document page to show the final result
            App.navigateTo('document');

        } catch (e) {
            App.toast('Pipeline error: ' + e.message, 'error');
        } finally {
            btn.disabled = false;
            btn.textContent = '⚡ Process Trade (Full Pipeline)';
        }
    }

    function readXmlFile(file) {
        const reader = new FileReader();
        reader.onload = (e) => {
            document.getElementById('xml-paste-input').value = e.target.result;
            App.toast('File loaded: ' + file.name, 'info');
        };
        reader.readAsText(file);
    }

    async function parseXml() {
        const xml = document.getElementById('xml-paste-input').value.trim();
        if (!xml) return App.toast('Please provide XML content', 'error');

        currentXmlContent = xml;
        try {
            const result = await API.uploadTradeXML(xml);
            if (result.status === 'success') {
                currentTradeData = result.trade;
                showParseResult(result.trade);
                App.toast('XML parsed successfully', 'success');
            } else {
                App.toast('Parse failed: ' + (result.detail || 'Unknown error'), 'error');
            }
        } catch (e) {
            App.toast('Parse error: ' + e.message, 'error');
        }
    }

    async function parseJson() {
        const jsonStr = document.getElementById('json-input').value.trim();
        if (!jsonStr) return App.toast('Please provide JSON content', 'error');

        try {
            const result = await API.uploadTradeJSON(jsonStr);
            if (result.status === 'success') {
                currentTradeData = result.trade;
                showParseResult(result.trade);
                App.toast('JSON parsed successfully', 'success');
            }
        } catch (e) {
            App.toast('Parse error: ' + e.message, 'error');
        }
    }

    function parseForm() {
        const PRODUCT_ASSET_MAP = {
            'IRS': 'Interest Rate', 'SWAPTION': 'Interest Rate',
            'FX_FORWARD': 'Foreign Exchange', 'FX_SWAP': 'Foreign Exchange',
            'CDS': 'Credit', 'EQUITY_SWAP': 'Equity',
        };

        const productType = document.getElementById('form-product-type').value;
        const trade = {
            trade_id: document.getElementById('form-trade-id').value,
            product_type: productType,
            asset_class: PRODUCT_ASSET_MAP[productType] || 'Interest Rate',
            dates: {
                trade_date: document.getElementById('form-trade-date').value,
                effective_date: document.getElementById('form-effective-date').value,
                maturity_date: document.getElementById('form-maturity-date').value,
            },
            notional: {
                amount: parseFloat(document.getElementById('form-notional').value) || 0,
                currency: document.getElementById('form-currency').value,
            },
            parties: [
                {
                    party_id: 'party1',
                    name: document.getElementById('form-party1-name').value,
                    role: 'dealer',
                    lei_code: document.getElementById('form-party1-lei').value || null,
                },
                {
                    party_id: 'party2',
                    name: document.getElementById('form-party2-name').value,
                    role: 'counterparty',
                    lei_code: document.getElementById('form-party2-lei').value || null,
                },
            ],
            legal: {
                governing_law: document.getElementById('form-governing-law').value,
                master_agreement: 'ISDA 2002',
                contractual_definitions: 'ISDA 2021',
            },
        };

        // Optional swap details
        const fixedRate = parseFloat(document.getElementById('form-fixed-rate').value);
        if (!isNaN(fixedRate) && fixedRate > 0) {
            trade.fixed_leg = {
                fixed_rate: fixedRate / 100,
                notional: trade.notional,
                payment_terms: { day_count_convention: '30/360', payment_frequency: 'Semi-Annual', business_day_convention: 'ModifiedFollowing' },
            };
        }

        const floatIndex = document.getElementById('form-float-index').value;
        if (floatIndex) {
            const spreadBps = parseFloat(document.getElementById('form-spread').value) || 0;
            trade.floating_leg = {
                reference_rate: floatIndex,
                spread: spreadBps / 10000,
                notional: trade.notional,
                payment_terms: { day_count_convention: 'ACT/360', payment_frequency: 'Quarterly', business_day_convention: 'ModifiedFollowing' },
                reset_frequency: 'Quarterly',
            };
        }

        currentTradeData = trade;
        showParseResult(trade);
        App.toast('Form data processed', 'success');
    }

    function showParseResult(trade) {
        const card = document.getElementById('parse-result-card');
        card.style.display = 'block';
        document.getElementById('parse-result-json').textContent = JSON.stringify(trade, null, 2);
    }

    function getCurrentTrade() { return currentTradeData; }
    function getCurrentXml() { return currentXmlContent; }

    return { init, getCurrentTrade, getCurrentXml };
})();
