import streamlit as st
import pandas as pd
import numpy as np
import re
import io
import zipfile
from datetime import timedelta
import dateutil.parser

# --- Page Configuration ---
st.set_page_config(page_title="WhatsApp Lead Pendency Automator", page_icon="⚡", layout="centered")

# --- Custom Styling ---
st.markdown("""
<style>
    .main-title {color: #ffffff; font-weight: 800; font-size: 2.5rem; margin-bottom: 0.5rem;}
    .sub-title {color: #a0aec0; font-size: 1rem; margin-bottom: 2rem;}
    .stButton>button {background-color: #3b82f6; color: white; border-radius: 6px; font-weight: bold; padding: 10px 20px;}
    .stButton>button:hover {background-color: #2563eb; border-color: #2563eb;}
    .stDownloadButton>button {background-color: #10b981; color: white; width: 100%; border-radius: 6px; font-weight: bold; padding: 15px;}
    .stDownloadButton>button:hover {background-color: #059669; border-color: #059669;}
</style>
""", unsafe_allow_html=True)

st.markdown("<h1 class='main-title'>📊 WhatsApp Lead Pendency Automator</h1>", unsafe_allow_html=True)
st.markdown("<p class='sub-title'>Upload your sheets below. The system will match Lead IDs, extract the latest remarks, calculate dates, and assign the correct pendency status.</p>", unsafe_allow_html=True)

# --- Upload Section ---
chat_file = st.file_uploader("1. Upload Cleaned_WhatsApp_Data (Excel or .txt/.zip)", type=['txt', 'zip', 'xlsx'])
pendency_file = st.file_uploader("2. Upload Rough - Creation Pendency (Excel)", type=['xlsx'])

st.write("---")

# --- Helper Functions ---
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

# --- Execution ---
process_button = st.button("Run Automation")

if process_button:
    if not chat_file or not pendency_file:
        st.error("⚠️ Please upload BOTH files before clicking run.")
    else:
        with st.status("⚡ Running Automation...", expanded=True) as status:
            try:
                st.write("Reading Chat Data...")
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

                st.write("Finding latest updates per Lead ID...")
                if 'Time' in df_chat.columns and 'Date' in df_chat.columns:
                    df_chat['Time'] = df_chat['Time'].fillna('')
                    df_chat['Date'] = df_chat['Date'].fillna('')
                    
                    # ---> THE FIX: Safely apply the regex using pure python instead of the PyArrow string engine <---
                    df_chat['Clean_Time'] = df_chat['Time'].apply(lambda x: re.sub(r'[\u202f\u200e\u202a\u202c\u202d\u2069]', ' ', str(x)))
                    
                    df_chat['DateTime_str'] = df_chat['Date'].astype(str) + ' ' + df_chat['Clean_Time']
                    df_chat['DateTime'] = pd.to_datetime(df_chat['DateTime_str'], format='mixed', dayfirst=True, errors='coerce')
                    df_chat = df_chat.sort_values(by='DateTime', ascending=False)
                
                df_chat_valid = df_chat.dropna(subset=['Booking/Lead ID']).copy()
                df_chat_valid['Clean_ID'] = df_chat_valid['Booking/Lead ID'].apply(clean_id_str)
                df_chat_valid = df_chat_valid[df_chat_valid['Clean_ID'] != '']
                latest_chat = df_chat_valid.drop_duplicates(subset=['Clean_ID'], keep='first')
                msg_mapping = dict(zip(latest_chat['Clean_ID'], latest_chat['Message']))

                st.write("Updating Pendency Sheet...")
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
                
                output_buffer = io.BytesIO()
                df_pen.to_excel(output_buffer, index=False, engine='openpyxl')
                output_buffer.seek(0)
                
                status.update(label="✅ All Done!", state="complete", expanded=False)
                
                st.write("")
                st.download_button("📥 Download Final Updated Sheet", data=output_buffer, file_name="Final_Updated_Pendency_List.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                
                st.write("---")
                st.subheader("👀 Preview")
                st.dataframe(df_pen.head(15))
                
            except Exception as e:
                status.update(label="❌ Error", state="error")
                st.error(f"Error processing files. Details: {e}")
