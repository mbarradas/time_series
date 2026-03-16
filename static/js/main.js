document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('forecast-form');
    const fileInput = document.getElementById('file');
    const fileMsg = document.querySelector('.file-msg');
    const dropArea = document.querySelector('.file-drop-area');
    const submitBtn = document.getElementById('submit-btn');
    const forecastLoader = document.getElementById('forecast-loader');
    const exploreBtn = document.getElementById('explore-btn');
    const exploreLoader = document.getElementById('explore-loader');
    const exploreBtnText = document.querySelector('.explore-btn-text');
    const forecastBtnText = document.querySelector('.btn-text');
    const errorMsg = document.getElementById('error-message');
    const metricsContainer = document.getElementById('metrics-container');
    const mapeValue = document.getElementById('mape-value');
    const rmseValue = document.getElementById('rmse-value');

    // Explore elements
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');
    const exploreSummary = document.getElementById('explore-summary');
    const exploreCharts = document.getElementById('explore-charts');
    const exploreEmptyState = document.getElementById('explore-empty-state');
    const aggSelect = document.getElementById('agg-select');
    const forecastEmptyState = document.getElementById('forecast-empty-state');

    let currentExploreData = null;

    // Drag and drop events
    ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
        dropArea.addEventListener(eventName, preventDefaults, false);
    });

    function preventDefaults(e) {
        e.preventDefault();
        e.stopPropagation();
    }

    ['dragenter', 'dragover'].forEach(eventName => {
        dropArea.addEventListener(eventName, () => dropArea.classList.add('dragover'), false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropArea.addEventListener(eventName, () => dropArea.classList.remove('dragover'), false);
    });

    dropArea.addEventListener('drop', (e) => {
        const dt = e.dataTransfer;
        const files = dt.files;
        if (files.length) {
            fileInput.files = files;
            updateFileDisplay();
        }
    });

    fileInput.addEventListener('change', async () => {
        updateFileDisplay();

        if (fileInput.files.length > 0) {
            const formData = new FormData();
            formData.append('file', fileInput.files[0]);

            try {
                const response = await fetch('/preview_columns', {
                    method: 'POST',
                    body: formData
                });
                const data = await response.json();

                if (response.ok && data.columns) {
                    const timeSelect = document.getElementById('time_column');
                    const valueSelect = document.getElementById('value_column');
                    const covariateSelect = document.getElementById('covariate_columns');

                    timeSelect.innerHTML = '';
                    valueSelect.innerHTML = '';
                    covariateSelect.innerHTML = '';

                    data.columns.forEach(col => {
                        // Time Column
                        const tOpt = document.createElement('option');
                        tOpt.value = col;
                        tOpt.textContent = col;
                        if (['date', 'time', 'timestamp', 'ds'].includes(col.toLowerCase())) tOpt.selected = true;
                        timeSelect.appendChild(tOpt);

                        // Value Column
                        const vOpt = document.createElement('option');
                        vOpt.value = col;
                        vOpt.textContent = col;
                        if (['value', 'y', 'sales', 'price'].includes(col.toLowerCase())) vOpt.selected = true;
                        valueSelect.appendChild(vOpt);

                        // Covariate Column
                        const cOpt = document.createElement('option');
                        cOpt.value = col;
                        cOpt.textContent = col;
                        covariateSelect.appendChild(cOpt);
                    });
                }
            } catch (e) {
                console.warn("Failed to fetch column preview:", e);
            }
        }
    });

    function updateFileDisplay() {
        if (fileInput.files.length > 0) {
            fileMsg.textContent = fileInput.files[0].name;
            fileMsg.style.color = 'var(--text-primary)';
        } else {
            fileMsg.textContent = 'Drag & Drop or Click to Upload';
            fileMsg.style.color = 'var(--text-secondary)';
        }
    }

    // Tab switching logic
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            tabBtns.forEach(b => b.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            document.getElementById(btn.dataset.target).classList.add('active');

            window.dispatchEvent(new Event('resize')); // Resize Plotly charts
        });
    });

    // Form submission
    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        if (fileInput.files.length === 0) {
            showError('Please select a file.');
            return;
        }

        const formData = new FormData(form);

        // UI states
        setLoading(true, 'forecast');
        hideError();

        try {
            const response = await fetch('/forecast', {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Failed to generate forecast.');
            }

            currentForecastData = data;
            renderChart(data);
            renderPivotTables(data);

            // Update metrics container layout
            metricsContainer.innerHTML = '';
            metricsContainer.style.display = 'flex';

            for (const [modelName, m] of Object.entries(data.metrics)) {
                if (m.mape === null && m.rmse === null) continue;

                const modelBlock = document.createElement('div');
                modelBlock.className = 'metric-box';
                modelBlock.innerHTML = `
                    <div style="font-size: 0.7rem; color: var(--accent); margin-bottom: 2px;">${modelName}</div>
                    <div style="display:flex; gap: 10px;">
                        <div><span class="metric-label">MAPE</span> <span class="metric-value" style="font-size:1rem;">${m.mape !== null ? m.mape + '%' : 'N/A'}</span></div>
                        <div><span class="metric-label">RMSE</span> <span class="metric-value" style="font-size:1rem;">${m.rmse !== null ? m.rmse : 'N/A'}</span></div>
                    </div>
                `;
                metricsContainer.appendChild(modelBlock);
            }

        } catch (error) {
            showError(error.message);
        } finally {
            setLoading(false, 'forecast');
        }
    });

    // Explore Data submission
    exploreBtn.addEventListener('click', async () => {
        if (fileInput.files.length === 0) {
            showError('Please select a file.');
            return;
        }

        const formData = new FormData(form);

        setLoading(true, 'explore');
        hideError();

        try {
            const response = await fetch('/explore', {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Failed to explore data.');
            }

            currentExploreData = data;

            // Switch to explore tab if not already active
            const exploreTabBtn = document.querySelector('[data-target="explore-view"]');
            if (exploreTabBtn && !exploreTabBtn.classList.contains('active')) {
                exploreTabBtn.click();
            }

            renderExploreView(data);

        } catch (error) {
            showError(error.message);
        } finally {
            setLoading(false, 'explore');
        }
    });

    function setLoading(isLoading, context = 'forecast') {
        const btn = context === 'forecast' ? submitBtn : exploreBtn;
        const loaderEl = context === 'forecast' ? forecastLoader : exploreLoader;
        const textEl = context === 'forecast' ? forecastBtnText : exploreBtnText;

        if (isLoading) {
            btn.disabled = true;
            textEl.style.display = 'none';
            loaderEl.style.display = 'block';
        } else {
            btn.disabled = false;
            textEl.style.display = 'block';
            loaderEl.style.display = 'none';
        }
    }

    function showError(message) {
        errorMsg.textContent = message;
        errorMsg.classList.remove('hidden');
    }

    function hideError() {
        errorMsg.classList.add('hidden');
    }

    const isDarkMode = true; // Based on our CSS
    const textColor = isDarkMode ? '#e6edf3' : '#24292e';
    const gridColor = isDarkMode ? 'rgba(255,255,255,0.1)' : 'rgba(0,0,0,0.1)';
    const bgColor = 'transparent';

    function renderChart(data) {
        if (forecastEmptyState) forecastEmptyState.style.display = 'none';

        const traceHistorical = {
            x: data.historical.time,
            y: data.historical.values,
            mode: 'lines',
            name: 'Historical Data',
            line: {
                color: '#8b949e',
                width: 2
            }
        };

        const traces = [traceHistorical];

        // Color palette for different models
        const colors = ['#58a6ff', '#3fb950', '#d2a8ff', '#ff7b72', '#f0883e'];
        let colorIdx = 0;

        // Process forecasts and potentially backtests
        for (const [modelName, forecast] of Object.entries(data.forecasts)) {
            const modelColor = colors[colorIdx % colors.length];

            const traceForecast = {
                x: forecast.time,
                y: forecast.values,
                mode: 'lines',
                name: `${modelName} Forecast`,
                line: { color: modelColor, width: 2, dash: 'dot' }
            };
            traces.push(traceForecast);

            // Check for backtest data
            if (forecast.backtest) {
                const traceBacktest = {
                    x: forecast.backtest.time,
                    y: forecast.backtest.values,
                    mode: 'markers',
                    name: `${modelName} Backtest`,
                    marker: { color: modelColor, size: 6, symbol: 'cross' }
                };
                traces.push(traceBacktest);
            }
            colorIdx++;
        }

        const layout = {
            title: '',
            paper_bgcolor: bgColor,
            plot_bgcolor: bgColor,
            font: {
                family: 'Inter, sans-serif',
                color: textColor
            },
            xaxis: {
                gridcolor: gridColor,
                zerolinecolor: gridColor,
                showgrid: true,
            },
            yaxis: {
                gridcolor: gridColor,
                zerolinecolor: gridColor,
                showgrid: true,
            },
            hovermode: 'x unified',
            legend: {
                orientation: 'h',
                y: 1.1,
                x: 0,
            },
            margin: {
                l: 50,
                r: 20,
                t: 50,
                b: 50
            },
            autosize: true
        };

        const config = {
            responsive: true,
            displayModeBar: false
        };

        Plotly.newPlot('chart', traces, layout, config);
    }

    function renderExploreView(data) {
        exploreEmptyState.style.display = 'none';
        exploreSummary.style.display = 'grid';
        exploreCharts.style.display = 'block';

        const s = data.summary;
        exploreSummary.innerHTML = `
            <div class="stat-card"><span class="label">Date Range</span><span class="value" style="font-size: 0.95rem">${s.min_date} <br>to<br> ${s.max_date}</span></div>
            <div class="stat-card"><span class="label">Total Rows</span><span class="value">${s.total_rows}</span></div>
            <div class="stat-card"><span class="label">Mean</span><span class="value">${s.mean}</span></div>
            <div class="stat-card"><span class="label">Std Dev</span><span class="value">${s.std}</span></div>
            <div class="stat-card"><span class="label">Min</span><span class="value">${s.min}</span></div>
            <div class="stat-card"><span class="label">Max</span><span class="value">${s.max}</span></div>
        `;

        renderAggChart(data, aggSelect.value);
        if (data.decomposition) {
            renderDecompChart(data.decomposition);
            renderAcfPacf(data.decomposition);
        } else {
            document.getElementById('decomp-chart').innerHTML = '<div class="empty-state">Not enough data patterns to perform seasonality decomposition.</div>';
            document.getElementById('acf-chart').innerHTML = '<div class="empty-state">No ACF data</div>';
            document.getElementById('pacf-chart').innerHTML = '<div class="empty-state">No PACF data</div>';
        }
    }

    aggSelect.addEventListener('change', (e) => {
        if (currentExploreData) renderAggChart(currentExploreData, e.target.value);
    });

    function renderAggChart(data, level) {
        const aggData = data.aggregations[level];
        if (!aggData || !aggData.time || aggData.time.length === 0) {
            document.getElementById('agg-chart').innerHTML = '<div class="empty-state">No data available for this aggregation level.</div>';
            return;
        }

        const trace = {
            x: aggData.time, y: aggData.values, mode: 'lines+markers', name: `${level} Average`,
            line: { color: '#58a6ff', width: 2 }, marker: { size: 4 }
        };

        const layout = {
            paper_bgcolor: bgColor, plot_bgcolor: bgColor,
            font: { family: 'Inter, sans-serif', color: textColor },
            xaxis: { gridcolor: gridColor, zerolinecolor: gridColor, showgrid: true },
            yaxis: { gridcolor: gridColor, zerolinecolor: gridColor, showgrid: true },
            hovermode: 'x unified', margin: { l: 50, r: 20, t: 10, b: 30 }, autosize: true
        };

        Plotly.newPlot('agg-chart', [trace], layout, { responsive: true, displayModeBar: false });
    }

    function renderDecompChart(decomp) {
        if (!decomp || !decomp.time) return;

        const baseTrace = { x: decomp.time, mode: 'lines', line: { width: 1.5 } };
        const tObserved = { ...baseTrace, y: decomp.observed, name: 'Observed', line: { color: '#8b949e', width: 1.5 }, xaxis: 'x', yaxis: 'y1' };
        const tTrend = { ...baseTrace, y: decomp.trend, name: 'Trend', line: { color: '#58a6ff', width: 2 }, xaxis: 'x', yaxis: 'y2' };
        const tSeasonal = { ...baseTrace, y: decomp.seasonal, name: 'Seasonal', line: { color: '#ff7b72', width: 1.5 }, xaxis: 'x', yaxis: 'y3' };
        const tResid = { ...baseTrace, y: decomp.resid, name: 'Residuals', mode: 'markers', marker: { size: 3, color: '#d2a8ff' }, xaxis: 'x', yaxis: 'y4' };

        const layout = {
            paper_bgcolor: bgColor, plot_bgcolor: bgColor, font: { family: 'Inter, sans-serif', color: textColor },
            hovermode: 'x unified', margin: { l: 50, r: 20, t: 10, b: 40 }, showlegend: false,
            grid: { rows: 4, columns: 1, pattern: 'independent' }, xaxis: { showgrid: false, zeroline: false },
            yaxis1: { title: 'Observed', gridcolor: gridColor, domain: [0.78, 1] },
            yaxis2: { title: 'Trend', gridcolor: gridColor, domain: [0.52, 0.74] },
            yaxis3: { title: 'Seasonal', gridcolor: gridColor, domain: [0.26, 0.48] },
            yaxis4: { title: 'Residuals', gridcolor: gridColor, domain: [0, 0.22] }, autosize: true
        };

        Plotly.newPlot('decomp-chart', [tObserved, tTrend, tSeasonal, tResid], layout, { responsive: true, displayModeBar: false });
    }

    function renderAcfPacf(decomp) {
        if (!decomp.acf || !decomp.pacf || decomp.acf.length === 0) {
            document.getElementById('acf-chart').innerHTML = '<div class="empty-state">Not enough data for ACF.</div>';
            document.getElementById('pacf-chart').innerHTML = '<div class="empty-state">Not enough data for PACF.</div>';
            return;
        }

        const lags = Array.from({ length: decomp.acf.length }, (_, i) => i);

        const acfTrace = { x: lags, y: decomp.acf, type: 'bar', name: 'ACF', marker: { color: '#58a6ff' } };
        const pacfTrace = { x: lags, y: decomp.pacf, type: 'bar', name: 'PACF', marker: { color: '#3fb950' } };

        const baseLayout = {
            paper_bgcolor: bgColor, plot_bgcolor: bgColor, font: { family: 'Inter, sans-serif', color: textColor },
            margin: { l: 40, r: 20, t: 30, b: 40 }, showlegend: false,
            xaxis: { gridcolor: gridColor, zerolinecolor: gridColor }, yaxis: { gridcolor: gridColor, zerolinecolor: gridColor }
        };

        const acfLayout = { ...baseLayout, title: { text: 'Autocorrelation (ACF)', font: { size: 14 } } };
        const pacfLayout = { ...baseLayout, title: { text: 'Partial Autocorrelation (PACF)', font: { size: 14 } } };

        Plotly.newPlot('acf-chart', [acfTrace], acfLayout, { responsive: true, displayModeBar: false });
        Plotly.newPlot('pacf-chart', [pacfTrace], pacfLayout, { responsive: true, displayModeBar: false });
    }


    // fetchColumns(); // This function is not defined in the provided context, commenting out for syntax correctness.

    function renderPivotTables(data) {
        const forecasts = data.forecasts;
        const historical = data.historical;
        const container = document.getElementById('pivot-container');
        const tabsHeader = document.getElementById('pivot-tabs-header');
        const wrapper = document.getElementById('pivot-tables-wrapper');
        const exportBtnContainer = document.getElementById('export-btn-container');

        tabsHeader.innerHTML = '';
        wrapper.innerHTML = '';
        exportBtnContainer.innerHTML = '';

        if (!forecasts || Object.keys(forecasts).length === 0) {
            container.style.display = 'none';
            return;
        }

        container.style.display = 'block';

        const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
        let isFirstTab = true;

        for (const [modelName, forecastData] of Object.entries(forecasts)) {
            // Group by Year and Month
            const grouped = {};
            const yearlyTotals = {};
            const isForecastYear = {};

            // 1. Process Historical Data
            if (historical && historical.time) {
                for (let i = 0; i < historical.time.length; i++) {
                    processDateValue(historical.time[i], historical.values[i], false);
                }
            }

            // 2. Process Forecast Data
            if (forecastData && forecastData.time) {
                for (let i = 0; i < forecastData.time.length; i++) {
                    processDateValue(forecastData.time[i], forecastData.values[i], true);
                }
            }

            function processDateValue(dateStr, val, isForecast) {
                const dateObj = new Date(dateStr.replace(' ', 'T'));
                if (isNaN(dateObj)) return;

                const year = dateObj.getFullYear();
                const month = dateObj.getMonth();

                if (!grouped[year]) {
                    grouped[year] = new Array(12).fill(0);
                    yearlyTotals[year] = 0;
                }

                grouped[year][month] += val;
                yearlyTotals[year] += val;

                if (isForecast) {
                    isForecastYear[year] = true;
                }
            }

            // Sort years descending
            const sortedYears = Object.keys(grouped).sort((a, b) => parseInt(b) - parseInt(a));

            // Generate HTML
            const tabId = `pivot-tab-${modelName.replace(/\s+/g, '-')}`;

            // Generate Tab Button
            const tabBtnHtml = `
                <button class="tab-btn pivot-tab-btn ${isFirstTab ? 'active' : ''}" data-target="${tabId}" style="font-size: 0.95rem; margin-right: 1rem; padding: 0.4rem 0.8rem;">
                    ${modelName}
                </button>
            `;
            tabsHeader.insertAdjacentHTML('beforeend', tabBtnHtml);

            let html = `
                <div id="${tabId}" class="pivot-tab-content" style="display: ${isFirstTab ? 'block' : 'none'};">
                    <div class="pivot-table-container" style="background: rgba(0, 0, 0, 0.2); border: 1px solid var(--glass-border); border-radius: 8px; padding: 1rem; overflow-x: auto;">
                        <table class="pivot-table" style="background: transparent; border: none;">
                            <thead>
                                <tr>
                                    <th>Month</th>
                                    ${sortedYears.map(y => `<th class="${isForecastYear[y] ? 'forecast-col' : ''}">${y}${isForecastYear[y] ? ' <span style="font-size:0.65rem">(FCST)</span>' : ''}</th>`).join('')}
                                    <th class="total-col">Total</th>
                                </tr>
                            </thead>
                            <tbody>
            `;

            let grandTotal = 0;
            const monthlyTotals = new Array(12).fill(0);

            // Print rows by month (0 = Jan, 11 = Dec)
            for (let m = 0; m < 12; m++) {
                html += `<tr><td>${monthNames[m]}</td>`;
                let rowTotal = 0;

                for (const year of sortedYears) {
                    const monthVal = grouped[year][m];
                    const displayVal = monthVal === 0 ? '-' : monthVal.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

                    const tdClass = isForecastYear[year] ? 'style="background: rgba(88, 166, 255, 0.05);"' : '';
                    html += `<td ${tdClass}>${displayVal}</td>`;

                    rowTotal += monthVal;
                    monthlyTotals[m] += monthVal;
                }

                grandTotal += rowTotal;
                html += `<td class="total-col">${rowTotal.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}</td></tr>`;
            }

            // Print Grand Totals row for the years
            html += `<tr style="background: rgba(255,255,255,0.02); border-top: 2px solid var(--glass-border);">
                        <td style="font-weight: bold;">Grand Total</td>`;

            for (const year of sortedYears) {
                const tdClass = isForecastYear[year] ? 'style="background: rgba(88, 166, 255, 0.05);"' : '';
                html += `<td class="total-col" ${tdClass}>${yearlyTotals[year].toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}</td>`;
            }

            html += `<td class="total-col">${grandTotal.toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}</td></tr>`;

            html += `
                            </tbody>
                        </table>
                    </div>
                </div>
            `;

            wrapper.insertAdjacentHTML('beforeend', html);
            isFirstTab = false;
        }

        // Add Tab logic for the pivot tables specifically
        const pivotTabBtns = document.querySelectorAll('.pivot-tab-btn');
        const pivotTabContents = document.querySelectorAll('.pivot-tab-content');

        pivotTabBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                pivotTabBtns.forEach(b => b.classList.remove('active'));
                pivotTabContents.forEach(c => c.style.display = 'none');

                btn.classList.add('active');
                document.getElementById(btn.dataset.target).style.display = 'block';
            });
        });

        // Add Export to Excel Button if we generated tables
        if (forecasts && Object.keys(forecasts).length > 0) {
            const exportBtnHtml = `
                    <button id="export-excel-btn" class="btn-primary" style="margin: 0; padding: 0.4rem 0.8rem; display: flex; gap: 0.5rem; background: rgba(88, 166, 255, 0.2); border: 1px solid var(--accent); color: var(--accent); font-size: 0.85rem; width: auto;">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>
                        Export to Excel
                    </button>
            `;
            exportBtnContainer.insertAdjacentHTML('beforeend', exportBtnHtml);

            // Bind click event
            document.getElementById('export-excel-btn').addEventListener('click', async () => {
                const btn = document.getElementById('export-excel-btn');
                const originalText = btn.innerHTML;
                try {
                    btn.innerHTML = 'Exporting...';
                    btn.disabled = true;

                    const originalName = fileInput.files[0] ? fileInput.files[0].name : 'dataset.csv';
                    const baseName = originalName.lastIndexOf('.') !== -1 ? originalName.substring(0, originalName.lastIndexOf('.')) : originalName;
                    const targetFilename = `${baseName}_forecasted.xlsx`;

                    const payload = { ...currentForecastData, original_filename: targetFilename };

                    // Native HTML form submission triggers the browser's native download dialog reliably
                    const form = document.createElement('form');
                    form.method = 'POST';
                    form.action = '/export';
                    form.style.display = 'none';

                    const input = document.createElement('input');
                    input.type = 'hidden';
                    input.name = 'data';
                    input.value = JSON.stringify(payload);

                    form.appendChild(input);
                    document.body.appendChild(form);

                    form.submit();

                    // Cleanup and UI reset after synthetic delay
                    setTimeout(() => {
                        document.body.removeChild(form);
                        btn.innerHTML = originalText;
                        btn.disabled = false;
                    }, 1000);
                    btn.disabled = false;
                } catch (e) {
                    alert("Export failed: " + e.message);
                    btn.innerHTML = originalText;
                    btn.disabled = false;
                }
            });
        }
    }

});
