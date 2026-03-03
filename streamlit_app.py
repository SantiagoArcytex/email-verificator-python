"""
Streamlit GUI for CSV email verification with live progress and metrics.
"""
import io
import concurrent.futures
import streamlit as st
import pandas as pd

from fast_verify import check_email

# --- CONFIG ---
CHUNK_SIZE = 2000  # Emails per chunk for progress updates
DEFAULT_INPUT_PATH = "Export_Contacts_undefined_Jan_2026_2_22_PM.csv"

st.set_page_config(
    page_title="Email Verification",
    page_icon="✉️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for a cleaner look
st.markdown("""
<style>
    .stMetric { background: linear-gradient(135deg, #1e293b 0%, #334155 100%); padding: 1rem; border-radius: 0.5rem; }
    div[data-testid="stProgress"] > div { background: linear-gradient(90deg, #3b82f6, #8b5cf6); }
    .big-font { font-size: 1.1rem !important; }
</style>
""", unsafe_allow_html=True)

st.title("✉️ CSV Email Verifier")
st.caption("Load a CSV with an **Email** column, then run verification with live progress.")

# --- Sidebar: config ---
with st.sidebar:
    st.header("Configuration")
    use_upload = st.radio(
        "CSV source",
        ["Local file path", "Upload file"],
        index=0,
        help="Choose how to load the CSV.",
    )
    if use_upload == "Upload file":
        input_file = st.file_uploader("Choose CSV", type=["csv"], key="csv_upload")
        input_path = None
    else:
        input_path = st.text_input(
            "Path to CSV",
            value=DEFAULT_INPUT_PATH,
            help="Path relative to current directory or absolute.",
        )
        input_file = None

    max_workers = st.slider(
        "Parallel workers",
        min_value=5,
        max_value=100,
        value=50,
        step=5,
        help="Number of simultaneous email checks.",
    )

# --- Main: run verification ---
def load_dataframe():
    if input_file is not None:
        return pd.read_csv(io.BytesIO(input_file.getvalue()))
    try:
        return pd.read_csv(input_path)
    except FileNotFoundError:
        st.error(f"File not found: `{input_path}`. Use an absolute path or place the file in the app directory.")
        return None
    except Exception as e:
        st.error(f"Error loading CSV: {e}")
        return None

def run_verification():
    df = load_dataframe()
    if df is None:
        return

    df.columns = [c.strip() for c in df.columns]
    if "Email" not in df.columns:
        st.error(f"Column **Email** not found. Available: {list(df.columns)}")
        return

    emails = df["Email"].tolist()
    total = len(emails)
    chunks = [emails[i : i + CHUNK_SIZE] for i in range(0, total, CHUNK_SIZE)]

    st.success(f"Loaded **{total:,}** emails. Starting verification with **{max_workers}** workers.")
    progress_bar = st.progress(0.0, text="0%")
    metrics_placeholder = st.empty()
    status_placeholder = st.empty()

    all_status = []
    all_reason = []
    counts = {"valid": 0, "invalid": 0, "risky": 0}
    processed = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        for chunk in chunks:
            results = list(executor.map(check_email, chunk))
            for s, r in results:
                all_status.append(s)
                all_reason.append(r)
                counts[s] = counts.get(s, 0) + 1
            processed += len(chunk)
            pct = processed / total
            progress_bar.progress(pct, text=f"{pct*100:.1f}% — {processed:,} / {total:,}")
            with metrics_placeholder.container():
                c1, c2, c3 = st.columns(3)
                c1.metric("Valid", f"{counts['valid']:,}", "deliverable")
                c2.metric("Invalid", f"{counts['invalid']:,}", "rejected / bad")
                c3.metric("Risky", f"{counts['risky']:,}", "catch-all / timeout")
            status_placeholder.caption(f"Processed **{processed:,}** of **{total:,}** emails.")

    progress_bar.progress(1.0, text="100% — Done")
    status_placeholder.caption("Verification complete.")

    df["status"] = all_status
    df["reason"] = all_reason

    # Summary and chart
    st.subheader("Results summary")
    col1, col2 = st.columns([1, 2])
    with col1:
        summary = pd.DataFrame({
            "Status": ["Valid", "Invalid", "Risky"],
            "Count": [counts["valid"], counts["invalid"], counts["risky"]],
        })
        st.dataframe(summary, use_container_width=True, hide_index=True)
    with col2:
        st.bar_chart(summary.set_index("Status"))

    # Download
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download verified CSV",
        data=csv_bytes,
        file_name="fast_verified_output.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    if st.button("Run verification", type="primary", use_container_width=True):
        run_verification()
    else:
        st.info("Configure the CSV source and workers in the sidebar, then click **Run verification**.")
