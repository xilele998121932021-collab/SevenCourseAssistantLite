"""Browser inspection and playback session. Called only from the browser worker."""

import re
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from playwright.sync_api import Error

PROBE = Path(__file__).with_name("probe.js").read_text(encoding="utf-8")
FOCUS = "() => document.visibilityState === 'visible' && document.hasFocus()"
FRAME_VISIBLE = """el => {
  const r = el.getBoundingClientRect();
  if (!el.getClientRects().length || r.width <= 0 || r.height <= 0 ||
      r.right <= 0 || r.bottom <= 0 || r.top >= innerHeight || r.left >= innerWidth) return false;
  for (let node = el; node; node = node.parentElement || node.getRootNode().host) {
    const s = getComputedStyle(node);
    if (node.hidden || node.inert || node.getAttribute('aria-hidden') === 'true' ||
        s.visibility !== 'visible' || Number(s.opacity) === 0) return false;
  }
  return true;
}"""
LOGIN = re.compile(r"/(?:login|sso|cas|oauth|relogin)(?:[./_-]|$)", re.I)
QUIZ = re.compile(r"/(?:quiz|work|exam|test|homework)(?:[./_-]|$)", re.I)
INERT_LINK = re.compile(r"javascript:\s*(?:void\s*\(\s*0\s*\))?\s*;?", re.I)
CHAPTER_LINK = re.compile(
    r"""javascript:\s*getTeacherAjax\(\s*(?:\d+|'\d+'|"\d+")\s*,\s*(?:\d+|'\d+'|"\d+")\s*,\s*(?:\d+|'\d+'|"\d+")\s*\)\s*;?\s*""",
    re.I,
)
SCHOOL_COURSE_HOSTS = {"mooc1.shxj.edu.cn"}


class SessionStop(Exception):
    pass


def supported_site(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and (
        host == "chaoxing.com" or host.endswith(".chaoxing.com") or host in SCHOOL_COURSE_HOSTS
    )


def frame_allowed(frame):
    while frame.parent_frame is not None and frame.url in {"about:blank", "about:srcdoc", ""}:
        frame = frame.parent_frame
    return supported_site(frame.url)


def inspect(page, section_suggestions=None):
    videos, next_buttons = [], []
    stack = [page.main_frame]
    while stack:
        frame = stack.pop()
        if frame != page.main_frame:
            element = frame.frame_element()
            try:
                if not element.evaluate(FRAME_VISIBLE):
                    continue
            finally:
                element.dispose()
        parts = urlsplit(frame.url)
        host = parts.hostname or ""
        if LOGIN.search(parts.path) or (supported_site(frame.url) and host.startswith("passport")):
            raise SessionStop("检测到登录页，请在浏览器中登录后重新开始。")
        if QUIZ.search(parts.path):
            raise SessionStop("检测到测验或作业，请手动处理。")
        if frame == page.main_frame and not supported_site(frame.url):
            raise SessionStop("已离开学习通课程页面，请手动返回后重新开始。")
        action = "inspect-next" if section_suggestions is not None else "inspect"
        snapshot = frame.evaluate(PROBE, {"action": action})
        if snapshot["login"] or snapshot["verification"]:
            raise SessionStop("检测到登录或验证提示，请在浏览器中手动处理。")
        if snapshot["quiz"]:
            raise SessionStop("检测到测验或作业，请手动处理。")
        videos.extend((frame, facts) for facts in snapshot["videos"])
        next_buttons.extend((frame, key) for key in snapshot["next"])
        if section_suggestions is not None and snapshot["adjacentSection"] and frame_allowed(frame):
            section_suggestions.append((frame, snapshot["adjacentSection"]))
        stack.extend(frame.child_frames)
    if len(videos) > 1:
        raise SessionStop("发现多个可见视频，无法确定当前视频。")
    return (videos[0] if videos else None), next_buttons


def may_act(page, stopped):
    return not stopped.is_set() and not page.is_closed() and page.evaluate(FOCUS)


def activate(page, frame, action, data, stopped):
    if not frame_allowed(frame):
        raise SessionStop("控件不在受支持的学习通框架中，请手动操作。")
    if not may_act(page, stopped):
        raise SessionStop("课程页面已失去焦点，请返回后重新开始。")
    handle = frame.evaluate_handle(PROBE, {"action": action, **data})
    try:
        control = handle.as_element()
        if control is None:
            return False
        if action in {"next", "next-section"}:
            target = control.evaluate("""el => el.closest('a[href]')?.href ?? null""")
            page_parts = urlsplit(frame.url)
            school_chapter_link = (
                action == "next-section" and page_parts.hostname == "mooc1.shxj.edu.cn" and
                page_parts.path == "/mooc-ans/mycourse/studentstudy" and target and CHAPTER_LINK.fullmatch(target)
            )
            if target and not school_chapter_link and not INERT_LINK.fullmatch(target) and (
                not supported_site(target) or QUIZ.search(urlsplit(target).path) or LOGIN.search(urlsplit(target).path)
            ):
                raise SessionStop("下一项入口的链接无法确认，请手动选择。")
        if not may_act(page, stopped):
            raise SessionStop("课程页面已失去焦点，请返回后重新开始。")
        control.click(timeout=900)
        return True
    finally:
        handle.dispose()


def playable(video):
    return video["source"] and video["duration"] is not None and video["duration"] > 0


def section_message(suggestions):
    if len(suggestions) == 1:
        return f"目录下一节是「{suggestions[0][1]['title']}」。请检查本节任务后手动选择。"
    return "请先检查本节剩余任务，再从右侧目录手动选择下一节。"


class CourseSession:
    def __init__(self, stopped, report, log, follow_directory=False):
        self.stopped = stopped
        self.report = report
        self.log = log
        self.follow_directory = follow_directory

    def run(self, context):
        page = self.find_page(context)
        previous = None
        while not self.stopped.is_set():
            target = self.find_video(page, previous)
            if target is None:
                return
            frame, initial = target
            if not frame_allowed(frame):
                raise SessionStop("视频来自不受支持的框架，请手动播放。")
            if initial["rate"] != 1 or initial["seeking"]:
                raise SessionStop("当前视频未处于正常倍速，或正在跳转进度。请检查播放器。")
            if initial["ended"]:
                suggestions = []
                inspect(page, suggestions)
                raise SessionStop(f"当前视频已结束。{section_message(suggestions)}")
            if initial["paused"]:
                data = {"key": initial["key"], "source": initial["source"]}
                if not activate(page, frame, "play-button", data, self.stopped):
                    if not may_act(page, self.stopped) or not frame.evaluate(PROBE, {"action": "native-play", **data}):
                        raise SessionStop("未找到可用的播放控件。请在浏览器中手动播放，再点开始。")
            if not self.monitor(page, target):
                return
            if not self.advance(page, initial):
                return
            previous = (initial["key"], initial["source"])

    def find_page(self, context):
        self.report("等待切回课程浏览器…", "", 0, None)
        deadline = monotonic() + 30
        while not self.stopped.is_set():
            candidates = [page for page in context.pages if not page.is_closed() and page.evaluate(FOCUS)]
            if len(candidates) == 1:
                return candidates[0]
            if not context.pages or monotonic() >= deadline:
                raise SessionStop("找不到前台课程标签页，请打开课程后重新开始。")
            self.stopped.wait(0.25)
        raise SessionStop("已手动停止。")

    def check_page(self, page):
        if page.is_closed():
            raise SessionStop("课程标签页已关闭。")
        if not page.evaluate(FOCUS):
            raise SessionStop("课程页面已失去焦点，请返回后重新开始。")

    def find_video(self, page, previous):
        deadline = monotonic() + 12
        confirmed = None
        self.report("等待当前视频加载…" if previous is None else "等待下一个视频加载…", "", 0, None)
        while not self.stopped.is_set():
            self.check_page(page)
            try:
                video, _ = inspect(page)
            except Error as exc:
                # A changing frame tree is expected while a course page loads.
                if not any(text in str(exc).lower() for text in
                           ("execution context was destroyed", "frame was detached", "cannot find context")):
                    raise
                video = None
            if video and (playable(video[1]) or video[1]["canStart"]):
                identity = (video[0], video[1]["key"], video[1]["source"])
                is_new = previous is None or (
                    (identity[2] and identity[2] != previous[1]) or
                    (not identity[2] and identity[1] != previous[0])
                )
                if is_new and confirmed == identity:
                    return video
                confirmed = identity if is_new else None
            else:
                confirmed = None
            if monotonic() >= deadline:
                raise SessionStop("未找到可用的视频，请手动打开要播放的视频。")
            self.stopped.wait(0.3)
        return None

    def monitor(self, page, target):
        frame, initial = target
        started = last_progress = monotonic()
        previous_time = initial["time"]
        progressed = False
        interrupted = False
        announced = False
        while not self.stopped.is_set():
            self.check_page(page)
            match, _ = inspect(page)
            if (not match or match[0] != frame or match[1]["key"] != initial["key"] or
                    (initial["source"] and match[1]["source"] != initial["source"])):
                raise SessionStop("当前视频已改变，请手动确认后重新开始。")
            video = match[1]
            if not initial["source"]:
                initial["source"] = video["source"]
            if video["error"]:
                raise SessionStop(f"播放器报告媒体错误（{video['error']}）。")
            if video["rate"] != 1:
                raise SessionStop("检测到播放倍速变化，请检查播放器后重新开始。")
            interrupted |= (video["seeking"] or video["seeks"] != initial["seeks"] or
                            video["rateChanges"] != initial["rateChanges"])
            if video["ended"]:
                if interrupted or not progressed or video["ends"] <= initial["ends"]:
                    raise SessionStop("视频已结束，但无法确认自然播完，请手动选择下一项。")
                self.report("自然播放结束", video["title"], video["time"], video["duration"])
                self.log("当前视频自然播放结束。")
                return True
            if video["paused"] and (announced or monotonic() - started > 10):
                raise SessionStop("播放器已暂停或未开始播放，请在浏览器中检查。")
            if not video["paused"] and not announced:
                self.log("正在以正常速度监控当前视频。")
                announced = True
            if video["time"] > previous_time:
                progressed = True
                last_progress = monotonic()
            elif monotonic() - last_progress > 18:
                raise SessionStop("播放进度长时间没有变化，请检查播放器。")
            previous_time = video["time"]
            self.report("播放中 · 1×" if not video["paused"] else "等待播放器开始…",
                        video["title"], video["time"], video["duration"])
            self.stopped.wait(0.4)
        return False

    def advance(self, page, initial):
        confirmed = None
        previous_section = None
        deadline = monotonic() + 3
        while not self.stopped.is_set():
            self.check_page(page)
            suggestions = []
            video, candidates = inspect(page, suggestions)
            if (not video or video[1]["key"] != initial["key"] or
                    video[1]["source"] != initial["source"] or not video[1]["ended"] or
                    video[1]["seeks"] != initial["seeks"] or video[1]["rateChanges"] != initial["rateChanges"]):
                raise SessionStop("结束后页面状态已变化，请手动确认下一项。")
            if len(candidates) > 1:
                raise SessionStop("发现多个「下一个视频」入口，请手动选择。")
            if len(candidates) == 1 and candidates[0] == confirmed:
                frame, key = confirmed
                if not activate(page, frame, "next", {"key": key}, self.stopped):
                    raise SessionStop("「下一个视频」入口已改变或被遮挡，请手动选择。")
                self.log("已点击唯一可见的「下一个视频」入口。")
                return True
            confirmed = candidates[0] if candidates else None
            section = suggestions[0] if not candidates and len(suggestions) == 1 else None
            if monotonic() >= deadline:
                if self.follow_directory and section and section == previous_section and section[1]["key"]:
                    frame, item = section
                    if not activate(page, frame, "next-section", {"key": item["key"]}, self.stopped):
                        raise SessionStop("目录入口已改变或被遮挡，请手动选择。")
                    self.log(f"已从目录打开「{item['title']}」，等待视频。")
                    return True
                raise SessionStop(section_message(suggestions))
            previous_section = section
            self.stopped.wait(0.35)
        return False
