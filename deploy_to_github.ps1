# 有机-无机混合材料吸能分析系统 - GitHub Pages部署脚本
# 使用方法: 在PowerShell中运行此脚本
# 确保已安装Git并配置好GitHub账号

$repoName = "fbxineng"
$userName = "xuyb02"
$deployDir = "deploy"
$ghPagesBranch = "gh-pages"

Write-Host "==============================================" -ForegroundColor Cyan
Write-Host "有机-无机混合材料吸能分析系统 - GitHub Pages部署" -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host ""

# 检查部署目录是否存在
if (-not (Test-Path $deployDir)) {
    Write-Host "错误: 部署目录 $deployDir 不存在!" -ForegroundColor Red
    exit 1
}

# 检查Git是否安装
try {
    git --version | Out-Null
    Write-Host "[OK] Git已安装" -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Git未安装，请先安装Git" -ForegroundColor Red
    exit 1
}

# 检查是否已登录GitHub
try {
    $gitConfig = git config --global user.name
    if (-not $gitConfig) {
        Write-Host "[WARNING] 未配置Git用户信息" -ForegroundColor Yellow
        Write-Host "请运行以下命令配置:" -ForegroundColor Yellow
        Write-Host "  git config --global user.name ""Your Name""" -ForegroundColor Yellow
        Write-Host "  git config --global user.email ""your.email@example.com""" -ForegroundColor Yellow
    } else {
        Write-Host "[OK] Git用户: $gitConfig" -ForegroundColor Green
    }
} catch {
    Write-Host "[ERROR] 无法读取Git配置" -ForegroundColor Red
}

Write-Host ""
Write-Host "开始部署流程..." -ForegroundColor Cyan
Write-Host ""

# 进入部署目录
Set-Location $deployDir

# 初始化Git仓库（如果尚未初始化）
if (-not (Test-Path ".git")) {
    Write-Host "1. 初始化Git仓库..." -ForegroundColor Cyan
    git init
    git checkout -b $ghPagesBranch
    git remote add origin "https://github.com/$userName/$repoName.git"
    Write-Host "[OK] Git仓库初始化完成" -ForegroundColor Green
} else {
    Write-Host "1. Git仓库已存在" -ForegroundColor Cyan
    git checkout $ghPagesBranch
}

Write-Host ""

# 添加所有文件
Write-Host "2. 添加文件..." -ForegroundColor Cyan
git add .
Write-Host "[OK] 文件添加完成" -ForegroundColor Green

Write-Host ""

# 提交更改
$commitMsg = "Deploy to GitHub Pages - $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
Write-Host "3. 提交更改: $commitMsg" -ForegroundColor Cyan
git commit -m $commitMsg
Write-Host "[OK] 提交完成" -ForegroundColor Green

Write-Host ""

# 推送到GitHub
Write-Host "4. 推送到GitHub..." -ForegroundColor Cyan
git push -u origin $ghPagesBranch

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host "部署成功!" -ForegroundColor Green
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "访问地址: https://$userName.github.io/$repoName/" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "注意: GitHub Pages部署可能需要1-10分钟生效" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "验证步骤:" -ForegroundColor Cyan
    Write-Host "1. 访问 https://$userName.github.io/$repoName/" -ForegroundColor White
    Write-Host "2. 检查页面是否正常加载" -ForegroundColor White
    Write-Host "3. 测试霍普金森压杆分析功能" -ForegroundColor White
    Write-Host "4. 测试数字孪生滑块交互" -ForegroundColor White
    Write-Host "5. 测试形貌分析图像上传" -ForegroundColor White
} else {
    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Red
    Write-Host "部署失败!" -ForegroundColor Red
    Write-Host "==============================================" -ForegroundColor Red
    Write-Host ""
    Write-Host "可能的问题:" -ForegroundColor Yellow
    Write-Host "1. GitHub仓库不存在，请先创建: https://github.com/$userName/$repoName" -ForegroundColor White
    Write-Host "2. 网络连接问题，请检查网络" -ForegroundColor White
    Write-Host "3. Git认证问题，请检查GitHub凭据" -ForegroundColor White
    Write-Host ""
    Write-Host "建议使用GitHub CLI登录:" -ForegroundColor Cyan
    Write-Host "  gh auth login" -ForegroundColor White
}

# 返回原始目录
Set-Location ..

exit $LASTEXITCODE