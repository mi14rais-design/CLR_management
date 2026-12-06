"""Shared CSS matching the BookMySpace analytics dashboard design and accessibility rules."""

GLOBAL_CSS = """
<style>
/* Sidebar: 280px wide, matching the analytics dashboard's spacing and colours */
section[data-testid="stSidebar"] { width: 280px !important; min-width: 280px !important; }
[data-testid="stSidebarUserContent"] { padding: 32px 24px !important; }
[data-testid="stSidebarHeader"] { display: none; }
[data-testid="stSidebar"] hr { margin: 8px 0; border-color: #d9cfe5; }

/* Main area: keep top padding clear of Streamlit's mobile header bar */
[data-testid="stMainBlockContainer"] { padding: 48px 48px 64px !important; max-width: 1200px !important; }
[data-testid="stMain"] h1 { font-size: 34px; font-weight: 700; padding: 0 0 4px; color: #2d1a3d; }
[data-testid="stCaptionContainer"] { font-size: 15px; color: #5e5368; }
@media (max-width: 900px) {
  [data-testid="stMainBlockContainer"] { padding: 76px 24px 48px !important; }
}
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 76px 16px 48px !important; }
  [data-testid="stMain"] h1 { font-size: 26px; }
}

/* Keyboard accessibility: visible focus ring */
button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, a:focus-visible {
  outline: 3px solid #5b2d8e !important;
  outline-offset: 2px !important;
}

/* Sidebar branding & user card */
.clr-app { font-size: 22px; font-weight: 700; color: #2d1a3d; line-height: 1.2; }
.clr-sub { font-size: 14px; color: #5e5368; margin-top: 4px; }
.clr-user { background: #fff; border-radius: 8px; padding: 12px; display: flex; gap: 12px; align-items: center; }
.clr-avatar {
  width: 36px; height: 36px; border-radius: 50%; background: #2d1a3d; color: #fff; flex: none;
  display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 600;
}
.clr-user-name { font-size: 15px; font-weight: 600; color: #2d1a3d; }
.clr-user-role { font-size: 13px; color: #5e5368; }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] { padding: 10px 12px; border-radius: 6px; margin: 0; }
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p { font-size: 15px; color: #2d1a3d; }
.st-key-logout button {
  background: #fff;
  color: #2d1a3d;
  border: 1px solid #d9cfe5;
  border-radius: 6px;
  justify-content: center;
  width: 100%;
  font-weight: 500;
}
.st-key-logout button:hover { background: #f8f5fb; border-color: #b5a6c6; }

/* Login container */
.clr-login-head { max-width: 460px; margin: 16px auto 12px; }
.clr-login-title { font-size: 32px; font-weight: 700; color: #2d1a3d; line-height: 1.2; }
.clr-login-sub { font-size: 15px; color: #5e5368; margin-top: 6px; }
[data-testid="stForm"] {
  border: 1px solid #e7e0ef;
  border-radius: 8px;
  padding: 20px;
  background: #ffffff;
}

/* Panels, cards & status badges */
.clr-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; margin: 12px 0 20px; }
.clr-card {
  border: 1px solid #e7e0ef; border-radius: 8px; padding: 16px;
  background: #fff; color: #2d1a3d; min-width: 0; overflow-wrap: anywhere;
}
.clr-card-label { font-size: 13px; color: #5e5368; margin-bottom: 4px; }
.clr-card-value {
  font-size: 22px; font-weight: 600; line-height: 1.3; color: #2d1a3d;
  font-variant-numeric: tabular-nums; overflow-wrap: anywhere;
}
.clr-note { font-size: 13px; color: #5e5368; margin-top: 4px; overflow-wrap: anywhere; }
.clr-panel { border: 1px solid #e7e0ef; border-radius: 8px; padding: 20px; background: #fff; color: #2d1a3d; margin-bottom: 16px; }
.clr-panel-title { font-size: 19px; font-weight: 600; margin-bottom: 8px; color: #2d1a3d; }
.clr-badge {
  display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
}
.clr-badge-student { background: #f1ebf8; color: #3c1053; border: 1px solid #b9a0d9; }
.clr-badge-staff { background: #fff3c4; color: #6b4a00; border: 1px solid #e5c258; }
.clr-badge-admin { background: #fde8e8; color: #8b1e1e; border: 1px solid #f5b4b4; }
.clr-status-confirmed { background: #f1ebf8; color: #3c1053; border: 1px solid #b9a0d9; }
.clr-status-pending { background: #fff3c4; color: #6b4a00; border: 1px solid #e5c258; }
.clr-status-completed { background: #5b2d8e; color: #ffffff; border: 1px solid #5b2d8e; }
.clr-status-cancelled { background: #f1ecf6; color: #4f4358; border: 1px solid #d3c8e0; }
.clr-status-no_show { background: #fde3d6; color: #8a3a10; border: 1px solid #f47230; }
.clr-status-waitlisted { background: #f3eefc; color: #4b2c85; border: 1px dashed #9c84d6; }
.clr-list { margin: 8px 0 0; padding-left: 18px; color: #2d1a3d; line-height: 1.6; }

/* Booking rows */
.clr-booking-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.clr-booking-title { font-size: 17px; font-weight: 600; color: #2d1a3d; }
.clr-booking-meta { font-size: 14px; color: #5e5368; margin-top: 4px; line-height: 1.5; }
.clr-empty { background: #f1ebf8; color: #3c1053; padding: 14px 16px; border-radius: 8px; font-size: 14px; }

/* Activity charts (matching the analytics dashboard) */
.clr-grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 16px; }
@media (max-width: 900px) { .clr-grid2 { grid-template-columns: 1fr; } }
.clr-bars { display: flex; flex-direction: column; gap: 10px; font-size: 14px; }
.clr-bar-row { display: grid; grid-template-columns: minmax(110px, 160px) 1fr 64px; gap: 10px; align-items: center; }
.clr-bar-label { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #2d1a3d; }
.clr-track { height: 14px; background: #f1ecf6; border-radius: 4px; overflow: hidden; }
.clr-fill { height: 14px; border-radius: 4px; }
.clr-num { font-variant-numeric: tabular-nums; text-align: right; font-size: 13px; color: #2d1a3d; }
.clr-wbars { display: flex; gap: 8px; align-items: flex-end; height: 130px; padding-top: 8px; overflow-x: auto; }
.clr-wbar { flex: 1; min-width: 44px; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; }
.clr-wbar-pair { display: flex; gap: 3px; align-items: flex-end; width: 100%; justify-content: center; height: 92px; }
.clr-wbar-b { width: 16px; border-radius: 3px 3px 0 0; }
.clr-wbar-n { font-size: 11px; color: #2d1a3d; margin-bottom: 3px; font-variant-numeric: tabular-nums; }
.clr-wbar-lbl { font-size: 11px; color: #5e5368; margin-top: 4px; white-space: nowrap; }
.clr-legend { display: flex; gap: 16px; font-size: 13px; color: #5e5368; margin-bottom: 6px; flex-wrap: wrap; }
.clr-swatch { display: inline-block; width: 12px; height: 10px; border-radius: 2px; vertical-align: middle; margin-right: 5px; }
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
