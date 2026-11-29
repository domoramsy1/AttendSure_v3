# AttendSure Capstone Defense Demo Launcher (Delegates to root start_demo.ps1)
# File: D:\AttendSure_V3\scripts\start_demo.ps1

$RootLauncher = Join-Path (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)) "start_demo.ps1"
& $RootLauncher
