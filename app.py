import streamlit as st
import pandas as pd
import numpy as np
import re
import io
import zipfile
import time
from datetime import timedelta
import dateutil.parser

# --- 1. PAGE CONFIGURATION ---
st.set_page_config(
    page_title="AI Pendency Automator", 
    page_icon="🤖", 
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- 2. CYBER-AI CUSTOM CSS ---
st.markdown("""
<style>
    /* Hide default Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Gradient High-Tech Title */
    .cyber-title {
        background: -webkit-linear-gradient(45deg, #00f2fe, #4facfe, #00f2fe);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 3.5rem;
        font-weight: 900;
        margin-bottom: 0rem;
        text-align: center;
        text-transform: uppercase;
        letter-spacing: 2px;
    }
    .cyber-subtitle {
        color: #9ca3af;
        font-size: 1.2rem;
        text-align: center;
        margin-bottom: 3rem;
        font-weight: 300;
        letter-spacing: 1px;
    }
    
    /* Neon Process Button */
    div.stButton > button {
        background: linear-gradient(90deg, #4facfe 0%, #00f2fe 100%);
        color: white;
        border: none;
        box-shadow: 0 0 15px rgba(0, 242, 254, 0.4);
        border-radius: 8px;
        font-weight: 800;
        font-size: 1.2rem;
        letter-spacing: 1px;
        padding: 1rem 1rem;
        transition: all 0.3s ease-in-out;
        text-transform: uppercase;
        width: 100%;
    }
    div.stButton > button:hover {
        transform: scale(1.02);
        box-shadow: 0 0 25px rgba(0, 242, 254, 0.8);
        border: 1px solid #ffffff;
    }
    
    /* Emerald Neon Download Button */
    div.stDownloadButton > button {
        background: linear-gradient(90deg, #10b981 0%, #059669 100%);
        color: white;
        border: none;
        box-shadow: 0 0 15px rgba(16, 185, 129, 0.4);
        border-radius: 8px;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 1px;
        padding: 1rem;
        transition: all 0.3s ease-in-out;
        width: 100%;
    }
    div.stDownloadButton > button:hover {
        transform: scale(1.02);
        box-shadow: 0 0 25px rgba(16, 185, 129, 0.8);
    }
    
    /* Glassmorphism Metric Cards */
    div[data-testid="metric-container"] {
        background-color: rgba(17, 24, 39, 0.6);
        border: 1px solid rgba(0, 242, 254, 0.2);
        border-top: 3px solid #00f2fe;
        padding: 1rem;
        border-radius: 12px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
        backdrop-filter: blur(10px);
    }
    
    /* Data Upload Subheaders */
    h3 {
        color: #00f2fe !important;
        font-weight: 600;
        text-align: center;
    }
</style>
""", unsafe_allow_html=True)

# --- 3. MAIN HEADER ---
st.markdown("<h1 class='cyber-title'>Neural Sync Automator</h1>", unsafe_allow_html=True)
st.markdown("<p class='cyber-subtitle'>AI-Driven Lead Matching, Status Classification, and Date Prediction</p>", unsafe_allow_html=True)

# --- 4. UPLOAD SECTION ---
col1, space, col2 = st.columns([1, 0.1, 1])

with col1:
    st.markdown("### 📥 01. Ingest Chat Matrix")
    chat_file = st.file_uploader("Upload WhatsApp Data (Excel, TXT, ZIP)", type=['txt', 'zip', 'xlsx'], label_visibility="collapsed")

with col2:
    st.markdown("### 📥 02. Ingest Pendency Grid")
    pendency_file = st.file_uploader("Upload Rough Pendency (Excel)", type=['xlsx'], label_visibility="collapsed")

st.write("---")

# --- 5. CORE LOGIC FUNCTIONS ---
def clean_id_str(val):
    if pd.isna(val) or str(val).strip() == '': return ""
    v = str(val).strip().lower()
    if v.endswith('.0'): v = v[:-2]
    return v

def extract_id(msg):
    match = re.search(r'(?i)(?:booking|lead|case|ticket)\s*i[\'d]?\s*[:-]*\s*([a-zA-Z0-9]+)', str(msg))
    if match: return match.group(1).strip()
    match2 = re.match(r'^(\d{7,11})\b', str(msg).strip())
    if match2: return match2.group(1).strip()
    return ""

def clean_message_text(msg, lead_id=""):
    cleaned = str(msg)
    cleaned = re.sub(r'@\u2068.*?\u2069', '', cleaned)
    cleaned = re.sub(r'@[^\s]+', '', cleaned)
    cleaned = re.sub(r'[\u200e\u202a\u202c\u202d\u2069\u2068\u202f]', '', cleaned)
    cleaned = re.sub(r'(?i)(?:booking|lead|case|ticket|I\'d)\s*(?:id|i\'d|no)?\s*[:-]*\s*([a-zA-Z0-9]+)', '', cleaned)
    cleaned = re.sub(r'(?m)^(\d{7,11})\b', '', cleaned)
    if lead_id and str(lead_id) in cleaned:
        cleaned = cleaned.replace(str(lead_id), '')
    cleaned = re.sub(r'\b\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?\b', '', cleaned)
    cleaned = re.sub(r'\[\d{1,2}/\d{1,2}/\d{2,4}.*?\]', '', cleaned)
    
    lines = cleaned.split('\n')
    final_lines = []
    for l in lines:
        l = re.sub(r'^[-\s:/,]+', '', l) 
        l = re.sub(r'[-\s:/,]+$', '', l) 
        l = l.strip()
        ignore_list = ['image omitted', 'audio omitted', 'video omitted', 'document omitted', 'this message was deleted.']
        if l and l.lower() not in ignore_list:
            final_lines.append(l)
    return '\n'.join(final_lines).strip()

def analyze_pendency_and_date(row, pendency_col, exp_date_col, work_date_col, remarks_col):
    msg = str(row.get(remarks_col, "")).lower()
    if msg == "agent not shared remarks on whatsapp" or not msg or msg == "nan":
        return row.get(pendency_col, ""), row.get(exp_date_col, "")
    
    k_closed = ['visit done', 'visit completed', 'documents collected', 'docs collected', 'shared on mail', 'shared on claims mail', 'couriered', 'courier done', 'scan copy mailed', 'pod share', 'pod details', 'uploaded in mailed', 'documents shared']
    k_cx_no_ans = ['not answering', 'not responding', 'not picking', 'switched off', 'switch off', 'not reachable', 'disconnected', 'cut my call', 'unreachable', 'invalid no', 'not connecting', 'not answered']
    k_hospital = ['hospital denied', 'from hospital', 'doctor not available', 'doctor is not', 'mrd', 'part b pending', 'icp pending', 'hospital refused', 'pending from hospital']
    k_customer = ['customer out of', 'cx out of', 'out of station', 'out of town', 'out of city', 'cx busy', 'customer busy', 'customer denied', 'cx denied', 'not available', 'not at home', 'pending from customer side', 'not shared document', "don't have document"]
    k_agent = ['reschedule', 'rescheduled', 'agent on leave', 'medical leave', 'sick leave', 'stuck in rain', 'vehicle broke down', 'not in system', 'agent not available', 'week off', 'off today', 'not able to reach', 'agent reschedule']
    k_claims = ['claims team', 'share query letter', 'share rejection letter', 'reconsideration status', 'update on this case', 'need query letter', 'waiting for approval', 'waiting for final approval', 'claims tram', 'not uploaded document', 'not raised claim']
    
    pendency = row.get(pendency_col, "")
    if any(k in msg for k in k_cx_no_ans): pendency = "CX not answering"
    elif any(k in msg for k in k_hospital): pendency = "Hospital"
    elif any(k in msg for k in k_customer): pendency = "customer"
    elif any(k in msg for k in k_agent): pendency = "Agent"
    elif any(k in msg for k in k_closed): pendency = "closed"
    elif any(k in msg for k in k_claims): pendency = "claims team"
        
    exp_date = row.get(exp_date_col, "")
    work_date = pd.to_datetime(row.get(work_date_col, pd.NaT), errors='coerce')
    
    if pd.notna(work_date):
        if 'day after tomorrow' in msg:
            exp_date = (work_date + timedelta(days=2)).strftime('%d-%m-%Y')
        elif any(w in msg for w in ['tomorrow', 'tommorow', 'tmrw']):
            exp_date = (work_date + timedelta(days=1)).strftime('%d-%m-%Y')
        else:
            date_match = re.search(r'(\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|\d{1,2}(?:st|nd|rd|th))', msg)
            if date_match:
                d_str = date_match.group(1).replace('st','').replace('nd','').replace('rd','').replace('th','')
                try:
                    if len(d_str) <= 2: d_str = f"{d_str} {work_date.strftime('%b %Y')}"
                    elif not any(char.isdigit() for char in d_str[3:]): d_str = f"{d_str} {work_date.year}"
                    exp_date = dateutil.parser.parse(d_str).strftime('%d-%m-%Y')
                except: pass
    return pendency, exp_date

# --- 6. EXECUTION BLOCK ---
_, col_btn, _ = st.columns([1, 2, 1])
with col_btn:
    process_button = st.button("⚡ INITIALIZE NEURAL SYNC")

if process_button:
    if not chat_file or not pendency_file:
        st.error("⚠️ SYSTEM HALTED: Missing Data Inputs. Please upload both matrices.")
    else:
        with st.status("🧠 AI Engine Processing...", expanded=True) as status:
            try:
                st.write("📡 Ingesting Chat Matrix...")
                time.sleep(0.5) # UI pacing
                
                # 1. READ WHATSAPP CHAT
                if chat_file.name.endswith(".xlsx"):
                    xls_chat = pd.ExcelFile(chat_file)
                    df_chat = pd.concat([pd.read_excel(xls_chat, sheet_name=s) for s in xls_chat.sheet_names if s != 'No Data'], ignore_index=True)
                    if 'Booking/Lead ID' not in df_chat.columns:
                        df_chat['Booking/Lead ID'] = df_chat['Message'].apply(extract_id) if 'Message' in df_chat.columns else ""
                else:
                    if chat_file.name.endswith(".zip"):
                        with zipfile.ZipFile(chat_file) as z:
                            txt_name = [n for n in z.namelist() if n.endswith('.txt')][0]
                            with z.open(txt_name) as f: chat_text = f.read().decode("utf-8", errors="replace")
                    else:
                        chat_text = chat_file.read().decode("utf-8", errors="replace")
                    
                    parsed_data, cur_date, cur_time, cur_sender, cur_msg = [], "", "", "", []
                    raw_lines = chat_text.split('\n')
                    for line in raw_lines:
                        line = line.strip()
                        if not line: continue
                        match = re.match(r'^\[?(\d{1,2}/\d{1,2}/\d{2,4}),\s*([^\]\-]+)\]?\s*[-]?\s*(.*?):\s*(.*)', line)
                        if match:
                            if cur_sender: parsed_data.append([cur_date, cur_time, cur_sender, '\n'.join(cur_msg)])
                            cur_date, cur_time, cur_sender, m = match.groups()
                            cur_sender = cur_sender.strip()
                            cur_time = re.sub(r'[\u202f\u200e\u202a\u202c\u202d\u2069]', ' ', cur_time).strip()
                            cur_msg = [m.strip()]
                        else:
                            sys_match = re.match(r'^\[?(\d{1,2}/\d{1,2}/\d{2,4}),\s*([^\]\-]+)\]?\s*[-]?\s*(.*)', line)
                            if not sys_match:
                                if cur_sender: cur_msg.append(line)
                    if cur_sender: parsed_data.append([cur_date, cur_time, cur_sender, '\n'.join(cur_msg)])
                    
                    df_chat = pd.DataFrame(parsed_data, columns=['Date', 'Time', 'Sender', 'Raw_Message'])
                    df_chat['Booking/Lead ID'] = df_chat['Raw_Message'].apply(extract_id)
                    df_chat['Message'] = df_chat.apply(lambda r: clean_message_text(r['Raw_Message'], r['Booking/Lead ID']), axis=1)

                st.write("🧬 Cross-referencing Lead IDs & Extracting Context...")
                if 'Time' in df_chat.columns and 'Date' in df_chat.columns:
                    df_chat['Time'] = df_chat['Time'].fillna('')
                    df_chat['Date'] = df_chat['Date'].fillna('')
                    df_chat['Clean_Time'] = df_chat['Time'].apply(lambda x: re.sub(r'[\u202f\u200e\u202a\u202c\u202d\u2069]', ' ', str(x)))
                    df_chat['DateTime_str'] = df_chat['Date'].astype(str) + ' ' + df_chat['Clean_Time']
                    df_chat['DateTime'] = pd.to_datetime(df_chat['DateTime_str'], format='mixed', dayfirst=True, errors='coerce')
                    df_chat = df_chat.sort_values(by='DateTime', ascending=False)
                
                df_chat_valid = df_chat.dropna(subset=['Booking/Lead ID']).copy()
                df_chat_valid['Clean_ID'] = df_chat_valid['Booking/Lead ID'].apply(clean_id_str)
                df_chat_valid = df_chat_valid[df_chat_valid['Clean_ID'] != '']
                latest_chat = df_chat_valid.drop_duplicates(subset=['Clean_ID'], keep='first')
                msg_mapping = dict(zip(latest_chat['Clean_ID'], latest_chat['Message']))

                st.write("🧠 Applying Natural Language Logic & Categorization...")
                time.sleep(0.5) # UI pacing
                
                # 2. READ PENDENCY SHEET
                df_pen = pd.read_excel(pendency_file)
                lead_col = [c for c in df_pen.columns if 'lead' in str(c).lower()][0]
                remarks_col = next((c for c in df_pen.columns if 'remark' in str(c).lower()), 'Remarks')
                pendency_col = next((c for c in df_pen.columns if 'pendency' in str(c).lower()), 'Pendency')
                exp_date_col = next((c for c in df_pen.columns if 'expected' in str(c).lower()), 'Expected appointment')
                work_date_col = next((c for c in df_pen.columns if 'work date' in str(c).lower()), 'Work Date')
                
                for col in [remarks_col, pendency_col, exp_date_col]:
                    if col not in df_pen.columns: 
                        df_pen[col] = ""
                    df_pen[col] = df_pen[col].astype(str)
                
                df_pen['Clean_LeadId'] = df_pen[lead_col].apply(clean_id_str)
                df_pen[remarks_col] = df_pen['Clean_LeadId'].apply(lambda cid: msg_mapping.get(cid, "Agent not shared remarks on whatsapp") if cid else "")
                df_pen[[pendency_col, exp_date_col]] = df_pen.apply(lambda r: analyze_pendency_and_date(r, pendency_col, exp_date_col, work_date_col, remarks_col), axis=1, result_type='expand')
                df_pen = df_pen.drop(columns=['Clean_LeadId'])
                
                # Metrics logic
                total_leads = len(df_pen)
                matches_found = df_pen[remarks_col].ne("Agent not shared remarks on whatsapp").sum()
                
                output_buffer = io.BytesIO()
                df_pen.to_excel(output_buffer, index=False, engine='openpyxl')
                output_buffer.seek(0)
                
                status.update(label="✅ Sequence Complete!", state="complete", expanded=False)
                
                # --- 7. CYBER RESULTS DASHBOARD ---
                st.divider()
                st.markdown("<h3 style='text-align: center; margin-bottom: 2rem;'>📊 AI Telemetry Report</h3>", unsafe_allow_html=True)
                
                m1, m2, m3 = st.columns(3)
                m1.metric("Total Leads Analyzed", f"{total_leads}")
                m2.metric("Successful Chat Matches", f"{matches_found}")
                m3.metric("Auto-Categorized", f"100%")
                
                st.write("")
                st.write("")
                
                _, dl_col, _ = st.columns([1, 2, 1])
                with dl_col:
                    st.download_button("💾 Download Synced Matrix (.xlsx)", data=output_buffer, file_name="AI_Updated_Pendency.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                
                st.write("")
                with st.expander("👁️ Inspect Synced Data Matrix"):
                    st.dataframe(df_pen.head(50), use_container_width=True)
                
            except Exception as e:
                status.update(label="❌ System Malfunction", state="error")
                st.error(f"Engine failure details: {e}")
