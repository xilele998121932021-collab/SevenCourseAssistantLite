# Seven Course Assistant Lite

这是一个 Windows 桌面助手。它在你手动打开学习通课程后，以正常速度启动视频，显示当前视频和播放进度，并记录停止原因。需要 Windows 10/11，并安装 Google Chrome 或 Microsoft Edge。

## 从源码运行

安装 64 位 Python 3.11–3.13，解压源码，在包含 `app.py` 的目录中打开 PowerShell，执行以下命令。

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

应用会检查当前电脑的 Windows 应用注册信息、常用安装目录及系统搜索路径。找到 Google Chrome 就使用 Chrome，找不到时再寻找 Microsoft Edge。专用浏览器的数据分别保存在 `%LOCALAPPDATA%\SevenCourseAssistantLite\ChromeProfile` 和 `%LOCALAPPDATA%\SevenCourseAssistantLite\EdgeProfile`。首次使用对应浏览器或登录失效时，请手动登录。

如果安装时出现 `ReadTimeoutError`，可以保留已有的 `.venv`，仅为本次安装使用[清华 PyPI 镜像](https://mirrors.tuna.tsinghua.edu.cn/help/pypi/)。看到安装成功后，再运行 `app.py`。

```powershell
.\.venv\Scripts\python.exe -m pip install --timeout 120 --retries 5 -i https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple -r requirements.txt
```

## 使用

1. 在「课程入口」点击「打开学习通浏览器」。如果学校提供了 HTTPS 登录或课程链接，可先粘贴到「学校链接（可选）」。窗口右上角会显示实际打开的浏览器。
2. 在专用浏览器中手动登录并切换到学校的学生角色，然后进入具体的视频页面，把播放器滚动到可见位置。
3. 点击「开始播放」，然后在 30 秒内切回课程浏览器并保持它在前台。若浏览器阻止启动，请在网页中点播放，再回到助手点击「开始播放」并切回浏览器。
4. 如需通过右侧目录续播，先勾选「同章自动续播」，再点击「开始播放」。视频自然播完后，助手优先使用唯一明确的「下一个视频」按钮。只有目录时，助手会尝试打开同章唯一可见的相邻小节。打开后必须识别到新的视频才会播放，遇到测验或验证时会停下。点击「停止助手」会结束监控和切换。要暂停视频，请使用网页上的暂停按钮。

遇到测验、登录或验证提示、多个视频或下一视频入口、播放错误、页面失去焦点等情况时，窗口下方的事件日志会显示原因。请先在网页中处理，然后重新开始。应用保留网页对播放、验证、暂停和学习进度的控制。它只观察进度，从不调整倍速、拖动进度条、自动作答或提交。关闭应用会关闭专用浏览器。

## 页面兼容性

助手逐层检查可见的网页框架，并识别 HTML5 视频和有明确文字的按钮。自动操作仅适用于 HTTPS 的 `chaoxing.com`、其子域及学校课程域名 `mooc1.shxj.edu.cn`。学校自己的单点登录页面可以用于手动登录。对于只显示图标、使用自定义播放器、明确下一视频控件在屏幕外、或页面不提供可靠结束信号的课程，请使用网页控件。相同媒体地址在自动切换后不会被重新播放。每种学校的实际课程布局可能不同。

## 构建 Windows 可执行程序

在已经完成上述源码安装的 Windows PowerShell 中执行：

```powershell
.\.venv\Scripts\python.exe -m pip install "PyInstaller>=6.12,<7"
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --windowed --onefile --name SevenCourseAssistantLite --icon icon.ico --add-data "icon.ico;." --add-data "probe.js;." app.py
```

程序位于 `dist\SevenCourseAssistantLite.exe`，包含 Python、Qt 和 Playwright 所需的运行文件。可以单独复制 EXE 到安装了 Chrome 或 Edge 的 Windows 电脑。

参考：[Windows 应用注册路径](https://learn.microsoft.com/en-us/windows/win32/shell/app-registration) · [Playwright 的 Chrome 和 Edge 支持](https://playwright.dev/python/docs/browsers#google-chrome--microsoft-edge)

## 重新生成图标（可选）

仓库已包含运行和打包所需的图标。要换用自己的白底图稿，请先安装 Pillow，再执行 `python build_icon.py 图片路径.png`。脚本将更新 `icon.ico` 和 `icon_preview.png`。

## 开源许可

本项目采用 [Apache License 2.0](LICENSE)。第三方依赖遵循各自的许可证。
