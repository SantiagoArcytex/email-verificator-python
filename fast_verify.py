import pandas as pd
import dns.resolver
import smtplib
import re
import time
import concurrent.futures

# --- CONFIGURATION ---
INPUT_FILE = "Export_Contacts_undefined_Jan_2026_2_22_PM.csv"
OUTPUT_FILE = "fast_verified_output.csv"
MAX_WORKERS = 50  # Number of simultaneous checks.

# --- CONSTANTS ---
EMAIL_REGEX = re.compile(r"[^@]+@[^@]+\.[^@]+")
DISPOSABLE_DOMAINS = {"mailinator.com", "10minutemail.com", "guerrillamail.com"}
ROLE_BASED_PREFIXES = {"info", "support", "admin", "sales", "contact"}

def check_email(email):
    # 1. Static Checks
    if pd.isna(email) or not str(email).strip():
        return "invalid", "empty_email"
    
    email = str(email).strip()
    
    if not EMAIL_REGEX.match(email):
        return "invalid", "bad_syntax"

    try:
        local, domain = email.split('@')
    except ValueError:
        return "invalid", "bad_syntax"

    if domain.lower() in DISPOSABLE_DOMAINS:
        return "invalid", "disposable_domain"
    if local.lower() in ROLE_BASED_PREFIXES:
        return "invalid", "role_based"

    # 2. DNS Check
    try:
        records = dns.resolver.resolve(domain, 'MX')
        mx_record = str(records[0].exchange)
    except Exception:
        return "invalid", "no_mx"

    # 3. SMTP Checks
    def smtp_check(target_email):
        try:
            server = smtplib.SMTP(timeout=10)
            server.connect(mx_record)
            server.helo("example.com") 
            server.mail("verifier@example.com")
            code, _ = server.rcpt(target_email)
            server.quit()
            return code
        except Exception:
            return None

    # Check if domain accepts ALL emails (Catch-all)
    # We test a random fake email. If it returns 250 (OK), the server is a catch-all.
    catch_all_code = smtp_check(f"doesnotexist_{int(time.time())}@{domain}")
    if catch_all_code == 250:
         return "risky", "domain_accepts_all"

    # Real verification
    code = smtp_check(email)
    
    # Retry logic for soft fails
    if code in [421, 450, 451, 452, 503]:
        time.sleep(5)
        code = smtp_check(email)

    if code == 250:
        return "valid", "smtp_ok"
    elif code is None:
        return "risky", "smtp_timeout"
    elif code in [421, 450, 451, 452, 503]:
        return "risky", f"smtp_soft_fail_{code}"
    elif code == 550:
        return "invalid", "smtp_reject"
    else:
        return "invalid", f"smtp_{code}"

def main():
    print(f"Loading {INPUT_FILE}...")
    try:
        df = pd.read_csv(INPUT_FILE)
    except FileNotFoundError:
        print(f"Error: File '{INPUT_FILE}' not found. Please ensure the CSV is in the same directory.")
        return

    # Normalize column names just in case
    df.columns = [c.strip() for c in df.columns]

    if 'Email' not in df.columns:
        print("Error: 'Email' column not found in CSV.")
        print(f"Available columns: {df.columns.tolist()}")
        return

    print(f"Starting verification for {len(df)} contacts using {MAX_WORKERS} threads...")

    # use ThreadPoolExecutor to run checks in parallel
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # map guarantees results are returned in the same order as the input
        results = list(executor.map(check_email, df['Email']))

    # Assign results back to DataFrame
    df['status'] = [r[0] for r in results]
    df['reason'] = [r[1] for r in results]

    print(f"Saving results to {OUTPUT_FILE}...")
    df.to_csv(OUTPUT_FILE, index=False)
    print("Verification Complete!")

if __name__ == "__main__":
    main()
