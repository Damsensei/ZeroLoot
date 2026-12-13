# ZeroLoot — diagnostic rapide de l'environnement (lecture seule, ne modifie rien).
$tools = 'git','node','npm','python','uv','claude','codex','loom','rtk','rg','fd','jq','sg','gh','glab','gitleaks','trivy','k6','docker','semgrep'
foreach ($t in $tools) {
    $cmd = Get-Command $t -ErrorAction SilentlyContinue
    if ($cmd) {
        $v = (& $t --version 2>&1 | Where-Object { $_ -match '\d' } | Select-Object -First 1)
        Write-Host ("[OK]     {0,-9} {1}" -f $t, $v)
    } else {
        Write-Host ("[ABSENT] {0}" -f $t) -ForegroundColor Yellow
    }
}
Write-Host "`n--- Loom"
loom status 2>&1 | Select-Object -First 3
Write-Host "`n--- Git"
git -C $PSScriptRoot/.. status --short --branch
git -C $PSScriptRoot/.. worktree list
