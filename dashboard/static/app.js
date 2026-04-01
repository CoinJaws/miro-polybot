// ============================================================
// MiroFish Dashboard — WebSocket Client & Chart Rendering
// ============================================================

let ws = null;
let reconnectDelay = 1000;
let countdownInterval = null;
let nextCycleTime = null;
let pnlChart = null;
let marketOddsData = [];

// --- WebSocket ---
function connectWS() {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    try {
        ws = new WebSocket(`${proto}//${location.host}/ws`);
    } catch (e) {
        console.warn('WebSocket not available:', e);
        updateConnectionStatus(false);
        setTimeout(connectWS, reconnectDelay);
        reconnectDelay = Math.min(reconnectDelay * 2, 30000);
        return;
    }

    ws.onopen = () => {
        reconnectDelay = 1000;
        updateConnectionStatus(true);
    };

    ws.onclose = () => {
        updateConnectionStatus(false);
        setTimeout(connectWS, reconnectDelay);
        reconnectDelay = Math.min(reconnectDelay * 2, 30000);
    };

    ws.onerror = () => {
        try { ws.close(); } catch(e) {}
    };

    ws.onmessage = (event) => {
        try {
            const msg = JSON.parse(event.data);
            handleMessage(msg);
        } catch (e) {
            console.error('WS parse error:', e);
        }
    };
}

function handleMessage(msg) {
    switch (msg.type) {
        case 'trade_update': handleTradeUpdate(msg.data); break;
        case 'pnl_update': handlePnlUpdate(msg.data); break;
        case 'signal_update': handleSignalUpdate(msg.data); break;
        case 'status_update': handleStatusUpdate(msg.data); break;
        case 'position_update': handlePositionUpdate(msg.data); break;
    }
}

// --- Connection Status ---
function updateConnectionStatus(connected) {
    const badge = document.getElementById('liveBadge');
    const wsDot = document.getElementById('wsDot');
    const wsStatus = document.getElementById('wsStatus');

    if (connected) {
        badge.className = 'live-badge connected';
        badge.textContent = 'LIVE';
        wsDot.className = 'status-dot online';
        wsStatus.textContent = 'CONNECTED';
    } else {
        badge.className = 'live-badge disconnected';
        badge.textContent = 'OFFLINE';
        wsDot.className = 'status-dot offline';
        wsStatus.textContent = 'DISCONNECTED';
    }
}

// --- Trade Update ---
function handleTradeUpdate(data) {
    addTradeRow(data);
    // Update market odds
    if (data.market_question && data.market_price) {
        updateMarketOdds(data.market_question, data.market_price);
    }
}

function addTradeRow(trade) {
    const tbody = document.getElementById('tradesBody');
    const row = document.createElement('tr');

    const time = trade.timestamp ? new Date(trade.timestamp).toLocaleTimeString() : '--';
    const question = (trade.market_question || '').substring(0, 40);
    const direction = trade.direction || 'PASS';
    const pSwarm = trade.p_swarm ? (trade.p_swarm * 100).toFixed(1) + '%' : '--';
    const mktPrice = trade.market_price ? (trade.market_price * 100).toFixed(1) + '%' : '--';
    const edge = trade.edge ? (trade.edge * 100).toFixed(1) + '%' : '--';
    const size = trade.position_size_usd ? '$' + trade.position_size_usd.toFixed(2) : '--';
    const status = trade.status || 'UNKNOWN';

    let dirClass = 'badge-pass';
    if (direction === 'BUY_YES') dirClass = 'badge-yes';
    else if (direction === 'BUY_NO') dirClass = 'badge-no';

    let statusClass = 'badge-pass';
    if (status === 'DRY_RUN') statusClass = 'badge-dry';
    else if (status === 'FILLED') statusClass = 'badge-filled';
    else if (status === 'FAILED') statusClass = 'badge-failed';

    row.innerHTML = `
        <td>${time}</td>
        <td title="${trade.market_question || ''}">${question}</td>
        <td><span class="badge ${dirClass}">${direction}</span></td>
        <td>${pSwarm}</td>
        <td>${mktPrice}</td>
        <td>${edge}</td>
        <td>${size}</td>
        <td><span class="badge ${statusClass}">${status}</span></td>
    `;

    tbody.insertBefore(row, tbody.firstChild);

    // Keep max 50 rows
    while (tbody.children.length > 50) {
        tbody.removeChild(tbody.lastChild);
    }
}

// --- PNL Update ---
function handlePnlUpdate(data) {
    const pnl = data.total_pnl || 0;
    const trades = data.total_trades || 0;
    const winRate = data.win_rate || 0;
    const volume = data.total_volume || 0;
    const passes = data.total_passes || 0;

    const pnlStr = formatPnl(pnl);
    const isNeg = pnl < 0;

    document.getElementById('totalPnl').textContent = pnlStr;
    document.getElementById('totalPnl').className = 'big-number' + (isNeg ? ' negative' : '');
    document.getElementById('topPnl').textContent = pnlStr;
    document.getElementById('topPnl').style.color = isNeg ? 'var(--red)' : 'var(--green)';
    document.getElementById('totalTrades').textContent = trades;
    document.getElementById('topTrades').textContent = trades;
    document.getElementById('totalPasses').textContent = passes;
    document.getElementById('winRate').textContent = (winRate * 100).toFixed(0) + '%';
    document.getElementById('topWinRate').textContent = (winRate * 100).toFixed(0) + '%';
    document.getElementById('totalVolume').textContent = '$' + volume.toLocaleString();

    document.getElementById('pnlAllTime').textContent = pnlStr;
    document.getElementById('pnlAllTime').className = 'right' + (isNeg ? ' negative' : '');

    // Update chart
    if (pnlChart) {
        const now = new Date().toLocaleTimeString();
        pnlChart.data.labels.push(now);
        pnlChart.data.datasets[0].data.push(pnl);
        if (pnlChart.data.labels.length > 100) {
            pnlChart.data.labels.shift();
            pnlChart.data.datasets[0].data.shift();
        }
        pnlChart.draw();
    }
}

// --- Signal Update ---
function handleSignalUpdate(data) {
    const signal = data.signal || 'HOLD';
    const confidence = data.confidence || 0;
    const reasoning = data.reasoning || '';
    const market = data.market || '';

    const icon = document.getElementById('signalIcon');
    const text = document.getElementById('signalText');
    const sub = document.getElementById('signalSub');
    const mkt = document.getElementById('signalMarket');
    const fill = document.getElementById('confidenceFill');
    const val = document.getElementById('confidenceValue');

    let cls = 'hold';
    let iconChar = '\u25B2'; // triangle up
    if (signal === 'BUY_YES') { cls = 'buy-yes'; iconChar = '\u25B2'; }
    else if (signal === 'BUY_NO') { cls = 'buy-no'; iconChar = '\u25BC'; }

    icon.className = 'signal-icon ' + cls;
    icon.innerHTML = iconChar;
    text.className = 'signal-text ' + cls;
    text.textContent = signal.replace('_', ' ');
    sub.textContent = reasoning;
    mkt.textContent = market;
    fill.style.width = confidence + '%';
    val.textContent = confidence.toFixed(0) + '%';

    if (data.position_size) {
        sub.textContent += ` | $${data.position_size.toFixed(2)}`;
    }
}

// --- Status Update ---
function handleStatusUpdate(data) {
    const phase = (data.phase || 'UNKNOWN').toLowerCase();
    const phaseText = document.getElementById('phaseText');
    phaseText.textContent = (data.phase || 'UNKNOWN').toUpperCase();
    phaseText.className = 'phase-text ' + phase;

    if (data.cycle) {
        document.getElementById('topCycle').textContent = data.cycle;
    }

    if (data.next_cycle_in) {
        startCountdown(data.next_cycle_in);
    }

    // API status
    const apiDot = document.getElementById('apiDot');
    const apiStatus = document.getElementById('apiStatus');
    apiDot.className = 'status-dot online';
    apiStatus.textContent = 'ONLINE';
}

// --- Market Odds ---
function updateMarketOdds(question, yesPrice) {
    const existing = marketOddsData.findIndex(m => m.question === question);
    if (existing >= 0) {
        marketOddsData[existing].yesPrice = yesPrice;
    } else {
        marketOddsData.push({ question, yesPrice });
        if (marketOddsData.length > 8) marketOddsData.shift();
    }
    renderMarketOdds();
}

function renderMarketOdds() {
    const container = document.getElementById('marketOdds');
    if (marketOddsData.length === 0) {
        container.innerHTML = '<div class="empty-state">Waiting for data</div>';
        return;
    }

    container.innerHTML = marketOddsData.map(m => {
        const yesPct = (m.yesPrice * 100).toFixed(0);
        const noPct = (100 - m.yesPrice * 100).toFixed(0);
        return `
            <div class="odds-item">
                <div class="odds-label" title="${m.question}">${m.question.substring(0, 35)}</div>
                <div class="odds-bar">
                    <div class="odds-yes" style="width:${yesPct}%">${yesPct}%</div>
                    <div class="odds-no" style="width:${noPct}%">${noPct}%</div>
                </div>
            </div>
        `;
    }).join('');
}

// --- Position Update ---
function handlePositionUpdate(data) {
    // Future: update active positions table
}

// --- Countdown ---
function startCountdown(seconds) {
    nextCycleTime = Date.now() + seconds * 1000;
    if (countdownInterval) clearInterval(countdownInterval);
    countdownInterval = setInterval(updateCountdown, 1000);
    updateCountdown();
}

function updateCountdown() {
    const remaining = Math.max(0, Math.floor((nextCycleTime - Date.now()) / 1000));
    const mins = Math.floor(remaining / 60);
    const secs = remaining % 60;
    document.getElementById('countdown').textContent =
        `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
}

// --- Clock ---
function updateClock() {
    const now = new Date();
    document.getElementById('clock').textContent =
        now.toLocaleTimeString('en-US', { hour12: false });
}

// --- Helpers ---
function formatPnl(val) {
    const prefix = val >= 0 ? '+$' : '-$';
    return prefix + Math.abs(val).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

// --- Chart Init ---
function initChart() {
    const canvas = document.getElementById('pnlChart');
    pnlChart = new MiniChart(canvas);
    pnlChart.draw();
}

// --- Initial Data Load ---
async function loadInitialData() {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 3000);
    try {
        const opts = { signal: controller.signal };
        const [tradesRes, pnlRes, statusRes] = await Promise.all([
            fetch('/api/trades?limit=30', opts),
            fetch('/api/pnl', opts),
            fetch('/api/status', opts),
        ]);

        if (tradesRes.ok) {
            const { trades } = await tradesRes.json();
            const actual = trades.filter(t => t.direction !== 'PASS');
            actual.forEach(t => addTradeRow(t));

            // Populate market odds from trades
            trades.forEach(t => {
                if (t.market_question && t.market_price) {
                    updateMarketOdds(t.market_question, t.market_price);
                }
            });

            // Top wins
            const wins = actual.filter(t => t.pnl && t.pnl > 0)
                .sort((a, b) => b.pnl - a.pnl).slice(0, 5);
            renderTopWins(wins);
        }

        if (pnlRes.ok) {
            const { history } = await pnlRes.json();
            history.forEach(h => {
                if (pnlChart && h.total_pnl !== undefined) {
                    const time = h.timestamp ? new Date(h.timestamp).toLocaleTimeString() : '';
                    pnlChart.data.labels.push(time);
                    pnlChart.data.datasets[0].data.push(h.total_pnl);
                }
            });
            if (pnlChart) pnlChart.draw();
            if (history.length > 0) {
                handlePnlUpdate(history[history.length - 1]);
            }
        }

        if (statusRes.ok) {
            const status = await statusRes.json();
            if (status.phase) {
                handleStatusUpdate({ phase: status.phase, cycle: status.cycle_count });
            }
            if (status.stats) {
                handlePnlUpdate(status.stats);
            }
        }

        // Mark API as online if initial load succeeded
        document.getElementById('apiDot').className = 'status-dot online';
        document.getElementById('apiStatus').textContent = 'ONLINE';

    } catch (e) {
        console.warn('Initial load (expected if no backend):', e.name);
        document.getElementById('apiDot').className = 'status-dot offline';
        document.getElementById('apiStatus').textContent = 'OFFLINE';
    } finally {
        clearTimeout(timeout);
    }
}

function renderTopWins(wins) {
    const container = document.getElementById('topWins');
    if (wins.length === 0) {
        container.innerHTML = '<div class="empty-state">No wins yet</div>';
        return;
    }
    container.innerHTML = wins.map(w => `
        <div class="win-item">
            <span class="market">${(w.market_question || '').substring(0, 30)}</span>
            <span class="profit">+$${w.pnl.toFixed(2)}</span>
        </div>
    `).join('');
}

// --- Init ---
document.addEventListener('DOMContentLoaded', () => {
    initChart();
    updateClock();
    setInterval(updateClock, 1000);
    loadInitialData();
    // Delay WS connect to avoid blocking page load
    setTimeout(connectWS, 2000);
});
