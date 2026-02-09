# PowerShell script to extend AWS session duration
# Usage: .\extend_aws_session.ps1 [duration_in_hours]

param(
    [int]$DurationHours = 8  # Default to 8 hours
)

# Validate duration (max 12 hours)
if ($DurationHours -gt 12) {
    Write-Host "⚠️  Maximum session duration is 12 hours. Using 12 hours instead." -ForegroundColor Yellow
    $DurationHours = 12
}

if ($DurationHours -lt 1) {
    Write-Host "⚠️  Minimum session duration is 1 hour. Using 1 hour instead." -ForegroundColor Yellow
    $DurationHours = 1
}

# Convert hours to seconds
$DurationSeconds = $DurationHours * 3600

Write-Host "🔐 Logging in to AWS with $DurationHours hour(s) session duration..." -ForegroundColor Cyan
Write-Host "   (This equals $DurationSeconds seconds)" -ForegroundColor Gray

# Login with extended session duration
saml2aws login --idp-account trilogy --session-duration $DurationSeconds

if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Successfully authenticated!" -ForegroundColor Green
    Write-Host ""
    Write-Host "📋 To verify your session, run:" -ForegroundColor Cyan
    Write-Host "   aws sts get-caller-identity --profile trilogy" -ForegroundColor White
    Write-Host ""
    Write-Host "💡 Your credentials will expire in approximately $DurationHours hour(s)" -ForegroundColor Yellow
} else {
    Write-Host "❌ Authentication failed. Please check your credentials." -ForegroundColor Red
    Write-Host ""
    Write-Host "💡 If you get an error about session duration, the IAM role may not allow" -ForegroundColor Yellow
    Write-Host "   sessions longer than 1 hour. Contact your AWS administrator." -ForegroundColor Yellow
}

