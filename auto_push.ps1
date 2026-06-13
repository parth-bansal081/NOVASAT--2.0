while($true) {
    $status = git status --porcelain
    if ($status) {
        Write-Host "Changes detected. Uploading to GitHub..." -ForegroundColor Cyan
        git add .
        git commit -m "Auto-sync: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
        git push origin main
    }
    Start-Sleep -Seconds 60  # Checks for changes every minute
}