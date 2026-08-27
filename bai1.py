

from flask import Flask, render_template_string, request, jsonify, send_file
from datetime import datetime
import json
import os
import threading
import time
from pathlib import Path
import io
import zipfile

app = Flask(__name__)
app.config['SECRET_KEY'] = 'keylogger-demo-secret-key'

OUTBOX_DIR = 'outbox'
LOGS_DIR = 'logs'
LOG_FILE = 'keylog_demo.txt'

Path(OUTBOX_DIR).mkdir(exist_ok=True)
Path(LOGS_DIR).mkdir(exist_ok=True)

log_data = []
is_logging = False
event_count = 0
processing_thread = None

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Keylogger Demo - Web Version</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 20px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            padding: 30px;
        }
        header { text-align: center; margin-bottom: 30px; border-bottom: 2px solid #f0f0f0; padding-bottom: 20px; }
        header h1 { color: #333; font-size: 2.5em; margin-bottom: 5px; }
        .subtitle { color: #666; font-size: 1.1em; }
        
        .status-bar {
            display: flex; gap: 30px; background: #f8f9fa; padding: 15px 20px;
            border-radius: 10px; margin-bottom: 20px; flex-wrap: wrap;
        }
        .status-item { display: flex; align-items: center; gap: 8px; }
        .status-item .label { font-weight: 600; color: #555; }
        .status-on { color: #28a745; font-weight: 600; }
        .status-off { color: #dc3545; font-weight: 600; }
        
        .btn {
            padding: 10px 20px; border: none; border-radius: 8px; font-size: 14px;
            font-weight: 600; cursor: pointer; transition: all 0.3s ease;
            display: inline-flex; align-items: center; gap: 5px;
        }
        .btn:hover { transform: translateY(-2px); box-shadow: 0 5px 15px rgba(0,0,0,0.2); }
        .btn:active { transform: translateY(0); }
        .btn-primary { background: #007bff; color: white; }
        .btn-primary:hover { background: #0056b3; }
        .btn-success { background: #28a745; color: white; }
        .btn-success:hover { background: #1e7e34; }
        .btn-danger { background: #dc3545; color: white; }
        .btn-danger:hover { background: #c82333; }
        .btn-warning { background: #ffc107; color: #333; }
        .btn-warning:hover { background: #e0a800; }
        .btn-info { background: #17a2b8; color: white; }
        .btn-info:hover { background: #138496; }
        .btn-secondary { background: #6c757d; color: white; }
        .btn-secondary:hover { background: #5a6268; }
        
        .input-section { margin-bottom: 25px; }
        .input-controls { display: flex; gap: 10px; margin-bottom: 15px; flex-wrap: wrap; }
        .input-area { background: #f8f9fa; padding: 20px; border-radius: 10px; }
        .input-area label { display: block; margin-bottom: 10px; font-weight: 600; color: #333; }
        .input-area input {
            width: 100%; padding: 12px 15px; border: 2px solid #ddd;
            border-radius: 8px; font-size: 16px; transition: border-color 0.3s;
        }
        .input-area input:focus { outline: none; border-color: #007bff; }
        .input-area input:disabled { background: #e9ecef; cursor: not-allowed; }
        .key-hint { margin-top: 8px; color: #666; }
        
        .log-section { margin-bottom: 30px; }
        .log-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
        .log-header h2 { color: #333; font-size: 1.5em; }
        .log-actions { color: #666; font-size: 14px; }
        
        .log-display {
            background: #1e1e1e; color: #d4d4d4; font-family: 'Consolas', 'Monaco', monospace;
            padding: 20px; border-radius: 10px; min-height: 300px; max-height: 500px;
            overflow-y: auto; font-size: 14px; line-height: 1.6;
        }
        .log-display::-webkit-scrollbar { width: 8px; }
        .log-display::-webkit-scrollbar-track { background: #2d2d2d; border-radius: 4px; }
        .log-display::-webkit-scrollbar-thumb { background: #555; border-radius: 4px; }
        .log-display::-webkit-scrollbar-thumb:hover { background: #666; }
        .log-empty { color: #666; text-align: center; padding: 40px 0; }
        .log-entry { padding: 2px 0; border-bottom: 1px solid #2d2d2d; }
        .log-entry:last-child { border-bottom: none; }
        .timestamp { color: #6a9955; }
        .key { color: #dcdcaa; font-weight: bold; }
        .special-key { color: #ce9178; font-weight: bold; }
        .process-marker { color: #569cd6; font-weight: bold; }
        
        .outbox-section { border-top: 2px solid #f0f0f0; padding-top: 20px; }
        .outbox-section h2 { color: #333; font-size: 1.5em; margin-bottom: 15px; }
        .outbox-list {
            background: #f8f9fa; border-radius: 10px; padding: 15px;
            min-height: 100px; max-height: 300px; overflow-y: auto; margin-bottom: 10px;
        }
        .outbox-empty { color: #999; text-align: center; padding: 30px 0; }
        .outbox-item {
            background: white; padding: 12px 15px; margin-bottom: 8px;
            border-radius: 8px; border-left: 4px solid #007bff;
            display: flex; justify-content: space-between; align-items: center;
            transition: all 0.2s;
        }
        .outbox-item:hover { transform: translateX(5px); box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .outbox-item .file-name { font-weight: 600; color: #333; }
        .outbox-item .file-info { color: #666; font-size: 13px; }
        .outbox-item .file-info span { margin-left: 15px; }
        
        .toast {
            position: fixed; top: 20px; right: 20px; padding: 15px 25px;
            border-radius: 10px; color: white; font-weight: 600;
            z-index: 1000; animation: slideIn 0.5s ease; box-shadow: 0 5px 20px rgba(0,0,0,0.2);
        }
        .toast-success { background: #28a745; }
        .toast-error { background: #dc3545; }
        .toast-info { background: #17a2b8; }
        
        @keyframes slideIn {
            from { transform: translateX(100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(-10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .log-entry { animation: fadeIn 0.3s ease; }
        
        @media (max-width: 768px) {
            .container { padding: 15px; }
            .status-bar { flex-direction: column; gap: 10px; }
            .input-controls { flex-direction: column; }
            .input-controls .btn { width: 100%; justify-content: center; }
            .outbox-item { flex-direction: column; align-items: flex-start; gap: 5px; }
            .outbox-item .file-info span { margin-left: 0; margin-right: 15px; }
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🔐 Keylogger Demo</h1>
            <p class="subtitle">Mô phỏng thu thập phím - Bài tập thực hành</p>
        </header>

        <div class="status-bar">
            <div class="status-item">
                <span class="label">Trạng thái:</span>
                <span id="status" class="status-off">● Dừng</span>
            </div>
            <div class="status-item">
                <span class="label">Sự kiện:</span>
                <span id="event-count">0</span>
            </div>
            <div class="status-item">
                <span class="label">Lần xử lý:</span>
                <span id="last-processed">--:--:--</span>
            </div>
            <div class="status-item">
                <span class="label">Student ID:</span>
                <span id="student-id">SV001</span>
            </div>
        </div>

        <div class="input-section">
            <div class="input-controls">
                <button id="toggleBtn" class="btn btn-primary">▶ Bắt đầu ghi log</button>
                <button id="saveBtn" class="btn btn-success">💾 Lưu log</button>
                <button id="clearBtn" class="btn btn-danger">🗑 Xóa log</button>
                <button id="processBtn" class="btn btn-warning">⚡ Xử lý ngay</button>
                <button id="exportBtn" class="btn btn-info">📦 Export all</button>
            </div>
            
            <div class="input-area">
                <label for="keyInput">Nhập nội dung để mô phỏng gõ phím:</label>
                <input type="text" id="keyInput" placeholder="Gõ vào đây để mô phỏng keylogger..." disabled>
                <div class="key-hint">
                    <small>💡 Mẹo: Sử dụng các phím đặc biệt như Enter, Backspace, Space, Tab</small>
                </div>
            </div>
        </div>

        <div class="log-section">
            <div class="log-header">
                <h2>📝 Log đã ghi nhận</h2>
                <div class="log-actions">
                    <span id="log-count">0 sự kiện</span>
                </div>
            </div>
            <div id="logDisplay" class="log-display">
                <div class="log-empty">Chưa có dữ liệu. Bắt đầu ghi log và nhập nội dung...</div>
            </div>
        </div>

        <div class="outbox-section">
            <h2>📁 Outbox - Dữ liệu đã xử lý</h2>
            <div id="outboxList" class="outbox-list">
                <div class="outbox-empty">Chưa có dữ liệu trong outbox</div>
            </div>
            <button id="refreshOutboxBtn" class="btn btn-secondary">🔄 Làm mới</button>
        </div>
    </div>

    <script>
        const API_BASE = '/api';
        
        const statusEl = document.getElementById('status');
        const eventCountEl = document.getElementById('event-count');
        const lastProcessedEl = document.getElementById('last-processed');
        const toggleBtn = document.getElementById('toggleBtn');
        const saveBtn = document.getElementById('saveBtn');
        const clearBtn = document.getElementById('clearBtn');
        const processBtn = document.getElementById('processBtn');
        const exportBtn = document.getElementById('exportBtn');
        const keyInput = document.getElementById('keyInput');
        const logDisplay = document.getElementById('logDisplay');
        const logCountEl = document.getElementById('log-count');
        const outboxList = document.getElementById('outboxList');
        const refreshOutboxBtn = document.getElementById('refreshOutboxBtn');
        
        let isLogging = false;
        let updateInterval = null;
        
        document.addEventListener('DOMContentLoaded', () => {
            loadStatus();
            loadLogs();
            loadOutbox();
            setupEventListeners();
            startAutoUpdate();
        });
        
        function setupEventListeners() {
            toggleBtn.addEventListener('click', toggleLogging);
            saveBtn.addEventListener('click', saveLog);
            clearBtn.addEventListener('click', clearLog);
            processBtn.addEventListener('click', processManual);
            exportBtn.addEventListener('click', exportAll);
            refreshOutboxBtn.addEventListener('click', loadOutbox);
            keyInput.addEventListener('keydown', handleKeyPress);
            keyInput.addEventListener('keyup', handleKeyUp);
        }
        
        function startAutoUpdate() {
            updateInterval = setInterval(() => {
                loadStatus();
                loadLogs();
            }, 2000);
        }
        
        async function loadStatus() {
            try {
                const response = await fetch(`${API_BASE}/status`);
                const data = await response.json();
                isLogging = data.is_logging;
                updateStatusUI(data);
            } catch (error) {
                console.error('Error loading status:', error);
            }
        }
        
        async function loadLogs() {
            try {
                const response = await fetch(`${API_BASE}/logs`);
                const data = await response.json();
                renderLogs(data.logs);
                logCountEl.textContent = `${data.count} sự kiện`;
            } catch (error) {
                console.error('Error loading logs:', error);
            }
        }
        
        async function loadOutbox() {
            try {
                const response = await fetch(`${API_BASE}/outbox`);
                const data = await response.json();
                renderOutbox(data.files);
            } catch (error) {
                console.error('Error loading outbox:', error);
            }
        }
        
        async function toggleLogging() {
            try {
                const response = await fetch(`${API_BASE}/toggle`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' }
                });
                const data = await response.json();
                
                if (data.success) {
                    isLogging = data.is_logging;
                    updateStatusUI({ is_logging: isLogging });
                    keyInput.disabled = !isLogging;
                    toggleBtn.textContent = isLogging ? '⏹ Dừng ghi log' : '▶ Bắt đầu ghi log';
                    showToast(data.message, 'success');
                    loadLogs();
                }
            } catch (error) {
                console.error('Error toggling logging:', error);
                showToast('Lỗi khi chuyển trạng thái', 'error');
            }
        }
        
        async function handleKeyPress(e) {
            if (!isLogging) return;
            const key = e.key;
            const specialKeys = ['Enter', 'Backspace', 'Tab', 'Escape', 
                                 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'];
            
            if (specialKeys.includes(key) || key === ' ') {
                e.preventDefault();
                await sendKeyPress(key);
            }
        }
        
        async function handleKeyUp(e) {
            if (!isLogging) return;
            const key = e.key;
            if (key.length === 1 && key.match(/[a-zA-Z0-9]/)) {
                await sendKeyPress(key);
            }
        }
        
        async function sendKeyPress(key) {
            try {
                const response = await fetch(`${API_BASE}/keypress`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ key: key })
                });
                const data = await response.json();
                if (data.success) {
                    if (key === 'Enter') keyInput.value = '';
                    loadLogs();
                    loadStatus();
                }
            } catch (error) {
                console.error('Error sending keypress:', error);
            }
        }
        
        async function saveLog() {
            try {
                const response = await fetch(`${API_BASE}/save`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' }
                });
                const data = await response.json();
                if (data.success) {
                    showToast(`Đã lưu log: ${data.filename} (${data.count} sự kiện)`, 'success');
                } else {
                    showToast(data.message, 'error');
                }
            } catch (error) {
                console.error('Error saving log:', error);
                showToast('Lỗi khi lưu log', 'error');
            }
        }
        
        async function clearLog() {
            if (!confirm('Bạn có chắc muốn xóa tất cả log?')) return;
            try {
                const response = await fetch(`${API_BASE}/clear`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' }
                });
                const data = await response.json();
                if (data.success) {
                    showToast('Đã xóa log', 'success');
                    loadLogs();
                    loadStatus();
                }
            } catch (error) {
                console.error('Error clearing log:', error);
                showToast('Lỗi khi xóa log', 'error');
            }
        }
        
        async function processManual() {
            try {
                const response = await fetch(`${API_BASE}/process_manual`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' }
                });
                const data = await response.json();
                if (data.success) {
                    showToast(data.message, 'success');
                    loadLogs();
                    loadOutbox();
                    loadStatus();
                } else {
                    showToast(data.message, 'error');
                }
            } catch (error) {
                console.error('Error processing manually:', error);
                showToast('Lỗi khi xử lý', 'error');
            }
        }
        
        function exportAll() {
            try {
                window.location.href = `${API_BASE}/export_all`;
                showToast('Đang tải xuống dữ liệu...', 'info');
            } catch (error) {
                console.error('Error exporting:', error);
                showToast('Lỗi khi export', 'error');
            }
        }
        
        function updateStatusUI(data) {
            if (data.is_logging) {
                statusEl.textContent = '● Đang ghi log';
                statusEl.className = 'status-on';
                toggleBtn.textContent = '⏹ Dừng ghi log';
                keyInput.disabled = false;
                keyInput.focus();
            } else {
                statusEl.textContent = '● Dừng';
                statusEl.className = 'status-off';
                toggleBtn.textContent = '▶ Bắt đầu ghi log';
                keyInput.disabled = true;
            }
            eventCountEl.textContent = data.event_count || 0;
            if (data.last_processed) {
                lastProcessedEl.textContent = data.last_processed;
            }
        }
        
        function renderLogs(logs) {
            if (!logs || logs.length === 0) {
                logDisplay.innerHTML = '<div class="log-empty">Chưa có dữ liệu. Bắt đầu ghi log và nhập nội dung...</div>';
                return;
            }
            let html = '';
            logs.forEach(log => {
                let displayLog = log;
                displayLog = displayLog.replace(/\[(\d{2}:\d{2}:\d{2})\]/g, '<span class="timestamp">[$1]</span>');
                displayLog = displayLog.replace(/ENTER|BACKSPACE|SPACE|TAB|ESC/g, '<span class="special-key">$&</span>');
                displayLog = displayLog.replace(/\[---.*?---\]/g, '<span class="process-marker">$&</span>');
                html += `<div class="log-entry">${displayLog}</div>`;
            });
            logDisplay.innerHTML = html;
            logDisplay.scrollTop = logDisplay.scrollHeight;
        }
        
        function renderOutbox(files) {
            if (!files || files.length === 0) {
                outboxList.innerHTML = '<div class="outbox-empty">Chưa có dữ liệu trong outbox</div>';
                return;
            }
            let html = '';
            files.forEach(file => {
                const sizeKB = (file.size / 1024).toFixed(2);
                html += `
                    <div class="outbox-item">
                        <span class="file-name">📄 ${file.name}</span>
                        <span class="file-info">
                            <span>📅 ${file.modified}</span>
                            <span>📊 ${sizeKB} KB</span>
                            <button onclick="viewOutboxFile('${file.name}')" class="btn btn-secondary" style="padding: 5px 10px; font-size: 12px;">
                                👁 Xem
                            </button>
                        </span>
                    </div>
                `;
            });
            outboxList.innerHTML = html;
        }
        
        async function viewOutboxFile(filename) {
            try {
                const response = await fetch(`${API_BASE}/outbox/${filename}`);
                const data = await response.json();
                if (response.ok) {
                    alert(`File: ${filename}\\n\\nStudent ID: ${data.student_id}\\nSố sự kiện: ${data.event_count}\\nThời gian: ${data.timestamp}\\n\\nDữ liệu mẫu:\\n${JSON.stringify(data.payload, null, 2)}`);
                } else {
                    showToast('Không thể đọc file', 'error');
                }
            } catch (error) {
                console.error('Error viewing outbox file:', error);
                showToast('Lỗi khi đọc file', 'error');
            }
        }
        
        function showToast(message, type = 'info') {
            const toast = document.createElement('div');
            toast.className = `toast toast-${type}`;
            toast.textContent = message;
            document.body.appendChild(toast);
            setTimeout(() => toast.remove(), 3000);
        }
        
        window.addEventListener('beforeunload', () => {
            if (updateInterval) clearInterval(updateInterval);
        });
    </script>
</body>
</html>
'''

class KeyloggerProcessor:
    def __init__(self):
        self.running = True
        self.last_processed = datetime.now()
        self.student_id = "SV001"
        
    def process_log(self):
        global log_data
        if not log_data:
            return {'success': False, 'message': 'Không có dữ liệu để xử lý'}
        
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "student_id": self.student_id,
            "event_count": len(log_data),
            "payload": log_data[-50:],
            "processed_at": timestamp
        }
        
        filename = f"log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath = os.path.join(OUTBOX_DIR, filename)
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(log_entry, f, ensure_ascii=False, indent=2)
            
            process_msg = f"\n[--- CHU KỲ XỬ LÝ {timestamp} ---]\n"
            process_msg += f"[{timestamp}] Đã đến thời điểm xử lý log\n"
            process_msg += f"[{timestamp}] Destination: SIMULATED_SERVER\n"
            process_msg += f"[{timestamp}] {len(log_data)} events would be transmitted\n"
            process_msg += f"[{timestamp}] Đã lưu vào outbox: {filename}\n"
            
            log_data.append(process_msg)
            
            return {
                'success': True,
                'message': f'Đã xử lý {len(log_data)} sự kiện',
                'filename': filename,
                'event_count': len(log_data)
            }
        except Exception as e:
            return {'success': False, 'message': f'Lỗi: {str(e)}'}

processor = KeyloggerProcessor()

def background_processing():
    while processor.running:
        time.sleep(30)
        if log_data:
            processor.process_log()

processing_thread = threading.Thread(target=background_processing, daemon=True)
processing_thread.start()

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/status', methods=['GET'])
def get_status():
    global is_logging, log_data
    return jsonify({
        'is_logging': is_logging,
        'event_count': len(log_data),
        'last_processed': processor.last_processed.strftime('%H:%M:%S') if processor.last_processed else None
    })

@app.route('/api/logs', methods=['GET'])
def get_logs():
    global log_data
    return jsonify({'logs': log_data, 'count': len(log_data)})

@app.route('/api/toggle', methods=['POST'])
def toggle_logging():
    global is_logging, log_data
    is_logging = not is_logging
    timestamp = datetime.now().strftime("%H:%M:%S")
    status = 'BẮT ĐẦU' if is_logging else 'DỪNG'
    log_data.append(f"[{timestamp}] ĐÃ {status} GHI LOG")
    return jsonify({
        'success': True,
        'is_logging': is_logging,
        'message': f'Đã {status} ghi log'
    })

@app.route('/api/keypress', methods=['POST'])
def keypress():
    global log_data, is_logging
    if not is_logging:
        return jsonify({'success': False, 'message': 'Chưa bắt đầu ghi log'}), 400
    
    data = request.get_json()
    key = data.get('key', '')
    timestamp = datetime.now().strftime("%H:%M:%S")
    
    key_map = {
        'Enter': 'ENTER', 'Backspace': 'BACKSPACE', 'Space': 'SPACE',
        'Tab': 'TAB', 'Escape': 'ESC', 'ArrowUp': '↑', 'ArrowDown': '↓',
        'ArrowLeft': '←', 'ArrowRight': '→'
    }
    
    display_key = key_map.get(key, key if len(key) == 1 else key)
    log_entry = f"[{timestamp}] {display_key}"
    log_data.append(log_entry)
    
    return jsonify({'success': True, 'log': log_entry, 'count': len(log_data)})

@app.route('/api/save', methods=['POST'])
def save_log():
    global log_data
    if not log_data:
        return jsonify({'success': False, 'message': 'Không có dữ liệu để lưu'}), 400
    
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"keylog_{timestamp}.txt"
        filepath = os.path.join(LOGS_DIR, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("=== KEYLOG DEMO ===\n")
            f.write(f"Student ID: SV001\n")
            f.write(f"Thời gian tạo: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Tổng số sự kiện: {len(log_data)}\n")
            f.write("-" * 40 + "\n")
            for entry in log_data:
                f.write(entry + "\n")
        
        return jsonify({
            'success': True,
            'filename': filename,
            'message': f'Đã lưu log vào {filename}',
            'count': len(log_data)
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f'Lỗi: {str(e)}'}), 500

@app.route('/api/clear', methods=['POST'])
def clear_log():
    global log_data
    log_data = []
    return jsonify({'success': True, 'message': 'Đã xóa log'})

@app.route('/api/outbox', methods=['GET'])
def get_outbox():
    files = []
    for filename in os.listdir(OUTBOX_DIR):
        if filename.endswith('.json'):
            filepath = os.path.join(OUTBOX_DIR, filename)
            stat = os.stat(filepath)
            files.append({
                'name': filename,
                'size': stat.st_size,
                'modified': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')
            })
    return jsonify({'files': sorted(files, key=lambda x: x['modified'], reverse=True)})

@app.route('/api/outbox/<filename>', methods=['GET'])
def get_outbox_file(filename):
    filepath = os.path.join(OUTBOX_DIR, filename)
    if not os.path.exists(filepath):
        return jsonify({'error': 'File not found'}), 404
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return jsonify(data)

@app.route('/api/export_all', methods=['GET'])
def export_all():
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, 'w') as zf:
        if log_data:
            log_content = "\n".join(log_data)
            zf.writestr('current_log.txt', log_content)
        
        for filename in os.listdir(OUTBOX_DIR):
            if filename.endswith('.json'):
                filepath = os.path.join(OUTBOX_DIR, filename)
                zf.write(filepath, f'outbox/{filename}')
        
        for filename in os.listdir(LOGS_DIR):
            if filename.endswith('.txt'):
                filepath = os.path.join(LOGS_DIR, filename)
                zf.write(filepath, f'logs/{filename}')
    
    memory_file.seek(0)
    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'keylogger_data_{datetime.now().strftime("%Y%m%d_%H%M%S")}.zip'
    )

@app.route('/api/process_manual', methods=['POST'])
def process_manual():
    result = processor.process_log()
    return jsonify(result)

if __name__ == '__main__':
    print("="*60)
    print("🔐 KEYLOGGER DEMO - WEB APPLICATION")
    print("="*60)
    print(f"📁 Outbox directory: {os.path.abspath(OUTBOX_DIR)}")
    print(f"📁 Logs directory: {os.path.abspath(LOGS_DIR)}")
    print("="*60)
    print("🌐 Server đang chạy tại: http://localhost:5000")
    print("⏹ Nhấn Ctrl+C để dừng server")
    print("="*60)
    app.run(debug=False, host='0.0.0.0', port=5000)