import os
import io
from flask import (
    Flask, render_template, send_file,
    redirect, url_for, request, flash, abort
)
import qrcode
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from gspread.utils import rowcol_to_a1

# — Config — 
BASE_DIR = os.path.dirname(__file__)
SERVICE_ACCOUNT_FILE = os.path.join(BASE_DIR, 'service_account.json')

SPREADSHEET_NAME     = 'CERIA_SKM'
WORKSHEET_NAME       = 'Form Responses 1'
EVALUATION_THRESHOLD = 3.0
FORM_URL             = 'https://forms.gle/9wdnAW4BkxVRGcKp7'

# — Setup Google Sheets API —
scope = [
    'https://spreadsheets.google.com/feeds',
    'https://www.googleapis.com/auth/drive'
]
creds = ServiceAccountCredentials.from_json_keyfile_name(
    SERVICE_ACCOUNT_FILE, scope
)
gc = gspread.authorize(creds)

try:
    sheet = gc.open(SPREADSHEET_NAME).worksheet(WORKSHEET_NAME)
except Exception:
    sheet = None

# — Flask App —
app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'ganti-dengan-secret-key-anda')

# — Helpers —
def get_remark(avg):
    if avg >= 3.5:
        return 'Sangat Baik'
    if avg >= 2.5:
        return 'Baik'
    if avg >= 1.5:
        return 'Kurang Baik'
    return 'Tidak Baik'

def fetch_all():
    if not sheet:
        return [], []
    all_vals = sheet.get_all_values()
    if len(all_vals) < 2:
        return (all_vals[0] if all_vals else []), []
    return all_vals[0], all_vals[1:]

# — Routes —
@app.route('/')
def home():
    return render_template('home.html', form_url=FORM_URL)

@app.route('/qr')
def qr_code():
    img = qrcode.make(FORM_URL)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return send_file(buf, mimetype='image/png')

@app.route('/dashboard')
def dashboard():
    headers, data = fetch_all()
    if not headers or not data:
        labels = averages = remarks = []
        avg_overall = 0
    else:
        meta = 8
        qcols = range(meta, len(headers) - 1)
        labels = [headers[i] for i in qcols]
        score_map = {
            'Tidak Baik': 1, 'Kurang Baik': 2,
            'Baik': 3, 'Sangat Baik': 4
        }

        sums = [0] * len(labels)
        cnts = [0] * len(labels)
        for row in data:
            for idx, col in enumerate(qcols):
                cell = row[col].strip()
                try:
                    s = float(cell)
                except ValueError:
                    s = score_map.get(cell, 0)
                if s:
                    sums[idx] += s
                    cnts[idx] += 1

        averages = [
            (sums[i] / cnts[i] if cnts[i] else 0)
            for i in range(len(labels))
        ]
        remarks = [get_remark(a) for a in averages]
        avg_overall = sum(averages) / len(averages) if averages else 0

    return render_template(
        'dashboard.html',
        labels=labels,
        averages=averages,
        remarks_data=zip(labels, averages, remarks),
        avg_overall=avg_overall,
        threshold=EVALUATION_THRESHOLD,
        form_url=FORM_URL
    )

@app.route('/manage')
def manage():
    headers, data_rows = fetch_all()
    return render_template(
        'manage.html',
        headers=headers,
        data_rows=data_rows
    )

@app.route('/delete/<int:row_idx>')
def delete(row_idx):
    if not sheet:
        abort(500, 'Gagal mengakses Google Sheets')
    sheet.delete_rows(row_idx)
    flash(f'Baris #{row_idx - 1} berhasil dihapus.')
    return redirect(url_for('manage'))

@app.route('/edit/<int:row_idx>', methods=['GET', 'POST'])
def edit(row_idx):
    headers, _ = fetch_all()
    if request.method == 'POST':
        updated = [request.form[f'col_{i}'] for i in range(len(headers))]
        last_col = rowcol_to_a1(1, len(headers))[:-1]
        rng = f'A{row_idx}:{last_col}{row_idx}'
        sheet.update(rng, [updated])
        flash(f'Baris #{row_idx - 1} berhasil diperbarui.')
        return redirect(url_for('manage'))

    row = sheet.row_values(row_idx)
    return render_template(
        'edit.html',
        headers=headers,
        row=row,
        row_idx=row_idx
    )

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
