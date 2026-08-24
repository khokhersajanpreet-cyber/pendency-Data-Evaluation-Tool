import streamlit as st
import pandas as pd
import re
from datetime import timedelta

def categorize_pendency(message):
    """Categorizes the pendency based on keywords in the WhatsApp message."""
    if pd.isna(message):
        return None
    
    msg = str(message).lower()
    
    if any(word in msg for word in ['shared', 'completed', 'done']):
        return 'Closed'
    elif any(word in msg for word in ['not answered', 'not answering', 'not reachable']):
        return 'CX not answering'
    elif any(word in msg for word in ['claim', 'claims']) and any(word in msg for word in ['not shared', 'not uploaded', 'fault']):
        return 'Claims team'
    elif 'hospital' in msg and any(word in msg for word in ['not shared', 'pending']):
        return 'Hospital'
    elif 'agent' in msg and any(word in msg for word in ['reschedule', 'not reach', 'visit']):
        return 'Agent'
    elif any(word in msg for word in ['customer', 'cx']) and any(word in msg for word in ['not shared', "don't have"]):
        return 'Customer'
    
    return None 

def extract_expected_date(message, work_date):
    """Calculates the expected date if 'tomorrow' or a specific date is mentioned."""
    if pd.isna(message):
        return None
        
    msg = str(message).lower()
    
    if 'tomorrow' in msg and pd.notna(work_date):
        try:
            date_obj = pd.to_datetime(work_date)
            return (date_obj + timedelta(days=1)).strftime('%Y-%m-%d')
        except:
            pass
            
    date_pattern = r'\b(\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)\b'
    match = re.search(date_pattern, msg)
    if match:
        return match.group(1)
        
    return None

# --- Website User Interface ---
st.set_page_config(page_title="WhatsApp Lead Automator", layout="centered")
st.title("📊 WhatsApp Lead Pendency Automator")
st.write("Upload your sheets below. The system will match Lead IDs, extract the latest remarks, calculate dates, and assign the correct pendency status.")

# File uploaders
wa_file = st.file_uploader("1. Upload Cleaned_WhatsApp_Data (Excel)", type=['xlsx', 'xls'])
pen_file = st.file_uploader("2. Upload Rough - Creation Pendency (Excel)", type=['xlsx', 'xls'])

if wa_file and pen_file:
    if st.button("Run Automation"):
        with st.spinner("Analyzing WhatsApp chats..."):
            try:
                # Read files
                df_wa = pd.read_excel(wa_file)
                df_pen = pd.read_excel(pen_file)
                
                # Sort WhatsApp data by date/time to ensure we grab the most recent message
                # Updated 'Time' to match the capital T in your file
                if 'Date' in df_wa.columns and 'Time' in df_wa.columns:
                    df_wa['DateTime'] = pd.to_datetime(df_wa['Date'].astype(str) + ' ' + df_wa['Time'].astype(str), errors='coerce')
                    df_wa = df_wa.sort_values(by='DateTime', ascending=True)
                
                # Keep only the last (most recent) message per Booking/Lead ID
                df_wa_recent = df_wa.drop_duplicates(subset=['Booking/Lead ID'], keep='last')
                
                # Updated 'Message' to match the capital M in your file
                wa_dict = df_wa_recent.set_index('Booking/Lead ID')['Message'].to_dict()
                
                # Update Pendency sheet
                for index, row in df_pen.iterrows():
                    lead_id = row['LeadId']
                    
                    if lead_id in wa_dict:
                        message = wa_dict[lead_id]
                        
                        # Updated 'Remarks ' to match the trailing space in your file
                        df_pen.at[index, 'Remarks '] = message
                        
                        pendency_status = categorize_pendency(message)
                        if pendency_status:
                            df_pen.at[index, 'Pendency'] = pendency_status
                            
                        expected_date = extract_expected_date(message, row.get('Work Date'))
                        if expected_date:
                            # Updated to match the double space in your file
                            df_pen.at[index, 'Expected  appointment'] = expected_date
                    else:
                        df_pen.at[index, 'Remarks '] = "Agent not shared remarks on whatsapp"
                
                st.success("✅ Analysis Complete!")
                
                # Create downloadable file
                output_filename = "Final_Pendency_Output.xlsx"
                df_pen.to_excel(output_filename, index=False)
                
                with open(output_filename, "rb") as file:
                    st.download_button(
                        label="⬇️ Download Completed Sheet",
                        data=file,
                        file_name=output_filename,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                    
            except Exception as e:
                st.error(f"Error processing files. Details: {e}")
