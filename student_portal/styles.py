"""Shared CSS matching the CLR Analytics dashboard design and accessibility rules."""

GLOBAL_CSS = """
<style>
/* Sidebar: 280px wide, matching CLR Analytics spacing and colours */
section[data-testid="stSidebar"] { width: 280px !important; min-width: 280px !important; }
[data-testid="stSidebarUserContent"] { padding: 32px 24px !important; }
[data-testid="stSidebarHeader"] { display: none; }
[data-testid="stSidebar"] hr { margin: 8px 0; border-color: #d5d8de; }

/* Main area: keep top padding clear of Streamlit's mobile header bar */
[data-testid="stMainBlockContainer"] { padding: 48px 48px 64px !important; max-width: 1200px !important; }
[data-testid="stMain"] h1 { font-size: 34px; font-weight: 700; padding: 0 0 4px; color: #31333f; }
[data-testid="stCaptionContainer"] { font-size: 15px; color: #5c5f6b; }
@media (max-width: 900px) {
  [data-testid="stMainBlockContainer"] { padding: 76px 24px 48px !important; }
}
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 76px 16px 48px !important; }
  [data-testid="stMain"] h1 { font-size: 26px; }
}

/* Keyboard accessibility: visible focus ring */
button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, a:focus-visible {
  outline: 3px solid #257de0 !important;
  outline-offset: 2px !important;
}

/* Sidebar branding & user card */
.clr-app { font-size: 22px; font-weight: 700; color: #31333f; line-height: 1.2; }
.clr-sub { font-size: 14px; color: #5c5f6b; margin-top: 4px; }
.clr-user { background: #fff; border-radius: 8px; padding: 12px; display: flex; gap: 12px; align-items: center; }
.clr-avatar {
  width: 36px; height: 36px; border-radius: 50%; background: #31333f; color: #fff; flex: none;
  display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 600;
}
.clr-user-name { font-size: 15px; font-weight: 600; color: #31333f; }
.clr-user-role { font-size: 13px; color: #5c5f6b; }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] { padding: 10px 12px; border-radius: 6px; margin: 0; }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p { font-size: 15px; color: #31333f; }
.st-key-logout button {
  background: #fff;
  color: #31333f;
  border: 1px solid #d5d8de;
  border-radius: 6px;
  justify-content: center;
  width: 100%;
  font-weight: 500;
}
.st-key-logout button:hover { background: #f8f9fb; border-color: #aeb4c0; }

/* Login container */
.clr-login-head { max-width: 460px; margin: 16px auto 12px; }
.clr-login-title { font-size: 32px; font-weight: 700; color: #31333f; line-height: 1.2; }
.clr-login-sub { font-size: 15px; color: #5c5f6b; margin-top: 6px; }
[data-testid="stForm"] {
  border: 1px solid #e6e9ef;
  border-radius: 8px;
  padding: 20px;
  background: #ffffff;
}

/* Panels, cards & status badges */
.clr-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 12px 0 20px; }
.clr-card {
  border: 1px solid #e6e9ef; border-radius: 8px; padding: 16px;
  background: #fff; color: #31333f; min-width: 0; overflow-wrap: anywhere;
}
.clr-card-label { font-size: 13px; color: #5c5f6b; margin-bottom: 4px; }
.clr-card-value {
  font-size: 22px; font-weight: 600; line-height: 1.3; color: #31333f;
  font-variant-numeric: tabular-nums; overflow-wrap: anywhere;
}
.clr-note { font-size: 13px; color: #5c5f6b; margin-top: 4px; overflow-wrap: anywhere; }
.clr-panel { border: 1px solid #e6e9ef; border-radius: 8px; padding: 20px; background: #fff; color: #31333f; margin-bottom: 16px; }
.clr-panel-title { font-size: 19px; font-weight: 600; margin-bottom: 8px; color: #31333f; }
.clr-badge {
  display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
}
.clr-badge-student { background: #e8f2fc; color: #0e3d7e; border: 1px solid #9dc8f7; }
.clr-badge-staff { background: #fff3c4; color: #6b4a00; border: 1px solid #e5c258; }
.clr-badge-admin { background: #fde8e8; color: #8b1e1e; border: 1px solid #f5b4b4; }
.clr-status-confirmed { background: #e8f2fc; color: #0e3d7e; border: 1px solid #9dc8f7; }
.clr-status-pending { background: #fff3c4; color: #6b4a00; border: 1px solid #e5c258; }
.clr-status-completed { background: #257de0; color: #ffffff; border: 1px solid #257de0; }
.clr-status-cancelled { background: #f0f2f6; color: #4a4d57; border: 1px solid #cfd4de; }
.clr-status-no_show { background: #fde3d6; color: #8a3a10; border: 1px solid #f47230; }
.clr-list { margin: 8px 0 0; padding-left: 18px; color: #31333f; line-height: 1.6; }

/* Booking rows */
.clr-booking-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.clr-booking-title { font-size: 17px; font-weight: 600; color: #31333f; }
.clr-booking-meta { font-size: 14px; color: #5c5f6b; margin-top: 4px; line-height: 1.5; }
.clr-empty { background: #e8f2fc; color: #004280; padding: 14px 16px; border-radius: 8px; font-size: 14px; }
</style>
"""

LOGIN_PAGE_CSS = """
<style>
section[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"],
[data-testid="collapsedControl"] {
  display: none !important;
}
[data-testid="stForm"] { max-width: 460px; margin: 0 auto; padding: 24px; }
[data-testid="stAlert"] { max-width: 460px; margin: 12px auto 0; }
</style>
"""
