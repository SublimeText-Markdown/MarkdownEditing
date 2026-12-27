import re
import subprocess

import sublime

from .view import MdeTextCommand


class MdeMarkdownLintMdlCommand(MdeTextCommand):
    def run(self, edit):
        try:
            is_windows = sublime.platform() == "windows"

            mdl_config = self.view.settings().get("mde.lint", {}).get("mdl", {})
            sublime.status_message("Linting file...")
            text_content = self.view.substr(sublime.Region(0, self.view.size()))
            text_content = text_content.encode("utf-8")

            executable_name = mdl_config.get("executable")
            if not executable_name:
                executable_name = "mdl.bat" if is_windows else "mdl"

            startupinfo = None
            if is_windows:
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE

            # call mdl version
            process = subprocess.Popen(
                [executable_name] + mdl_config.get("additional_arguments", []),
                bufsize=1024 * 1024 + len(text_content),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                startupinfo=startupinfo,
            )
            stdout, stderr = process.communicate(text_content)
            if stderr:
                result = False
                error = self.read_result(stderr)
                outputtxt = error
            else:
                result = self.read_result(stdout)
                outputtxt = result
                numerrs = len(result.split("\n"))
                sublime.status_message(f"MarkdownLint: {numerrs} error(s) found")

            window = self.view.window() or sublime.active_window()
            if outputtxt:
                output = window.create_output_panel("mde")
                output.run_command("insert", {"characters": outputtxt})
                window.run_command("show_panel", {"panel": "output.mde"})
            else:
                sublime.status_message("MarkdownLint: no errors found")
                window.destroy_output_panel("mde")

        except OSError as e:
            print(e)
            sublime.error_message(
                "It looks like markdownlint is not installed.\n"
                "Please make sure that it is installed and globally accessible as `mdl`."
            )
        except Exception as e:
            print(e)

    def read_result(self, stdout):
        r = str(stdout, encoding="utf-8")
        return r.strip().replace("\r", "").replace("(stdin):", "")


class MdeMarkdownLintCommand(MdeTextCommand):
    frontmatter = "meta.frontmatter"
    scope_block = "markup.raw.block.markdown"

    def run(self, edit):
        mddef = globals()["mddef"]
        text = self.view.substr(sublime.Region(0, self.view.size()))
        st = self.view.settings().get("mde.lint") or {}
        if "disable" not in st:
            resource = sublime.load_resource("Packages/MarkdownEditing/Preferences.sublime-settings")
            st = {**sublime.decode_value(resource)["mde.lint"], **st}

        uselist = []
        disablelist = st["disable"]
        for cl in mddef.__subclasses__():
            if cl.__name__ not in disablelist:
                uselist.append(cl)
        result = []
        for mddef in uselist:
            r = self.test(mddef(st.get(mddef.__name__, None), self.view), text)
            result.extend(r)
        window = self.view.window() or sublime.active_window()
        if len(result) > 0:
            sublime.status_message(f"MarkdownLint: {len(result)} error(s) found")
            result = sorted(result, key=lambda t: t[0])
            outputtxt = ""
            for t in result:
                row, _col = self.view.rowcol(t[0])
                outputtxt += f"line {row + 1}: {t[1]}, {t[2]}\n"
            output = window.create_output_panel("mde")
            output.run_command("append", {"characters": outputtxt})
            window.run_command("show_panel", {"panel": "output.mde"})
        else:
            sublime.status_message("MarkdownLint: no errors found")
            window.destroy_output_panel("mde")

    def test(self, tar, text):
        loc = tar.locator
        # print(tar)
        # print(repr(loc))
        it = re.finditer(loc, text, tar.flag)
        ret = []
        for mr in it:
            # print('find %d,%d' % (mr.start(tar.gid), mr.end(tar.gid)))
            if self.view.match_selector(mr.start(0), self.frontmatter):
                continue
            if self.view.match_selector(mr.start(0), self.scope_block):
                continue
            ans = tar.test(text, mr.start(tar.gid), mr.end(tar.gid))
            for p in ans:
                ret.append((p, str(tar), ans[p]))
                # (row, col) = self.view.rowcol(p)
                # print('line %d: %s, %s' % (row + 1, tar, ans[p]))

            # if not ans:
            #     ret = False
            #     (row, col) = self.view.rowcol(mr.start(tar.gid))
            #     print('line %d: %s ' % (row + 1, tar))
            if tar.finish:
                break

        return ret


class mddef:
    flag = 0
    gid = 0
    desc = "default"
    finish = False

    def __init__(self, settings, view):
        self.settings = settings

    def __str__(self):
        return self.__class__.__name__.upper() + " - " + self.desc


class md001(mddef):
    flag = re.MULTILINE
    desc = "Header levels should only increment by one level at a time"
    locator = r"^#{1,6}(?=[ \t])"

    lastMatch = None

    def test(self, text, s, e):
        ret = {}
        if self.lastMatch:
            n1 = len(self.lastMatch)
            n2 = e - s
            if n2 > n1 and n2 != n1 + 1:
                ret[s] = f"expected {n1 + 1}, {n2} found"
        self.lastMatch = text[s:e]
        return ret


class md002(mddef):
    flag = re.MULTILINE
    desc = "First header should be a h1 header"
    locator = r"^(?:#{1,6}(?=[ \t])|(?:\S[^\n]*\n)+?(?:-+|=+)$)"

    def test(self, text, s, e):
        ret = {}
        # print (text[s:e])
        self.finish = True
        if re.match(r"#{1,6}(?=[ \t])", text[s:e]):
            if e - s != 1:
                ret[s] = f"level {e - s} found"
        elif re.match(r"(?:[^\n]*\n)+?-+", text[s:e]):
            ret[s] = "level 2 found"
        return ret


class md003(mddef):
    flag = re.MULTILINE
    desc = "Header style"
    locator = r"^(?:#{1,6}[ \t]+[^\n]*|(?:\S[^\n]*\n)+?(?:-+|=+))$"

    ratx = r"^(#{1,6})[ \t]+(.*?)[ \t]*$"
    ratxc = r"^(#{1,6})[ \t]+(.*?)[ \t]+(#+)$"
    rsetext = r"^(?:\S[^\n]*\n)+?(?:-+|=+)$"

    def test(self, text, s, e):
        ret = {}
        t = text[s:e]
        if self.settings == "atx":
            if not re.match(self.ratx, t) or re.match(self.ratxc, t):
                ret[s] = "expected atx"
        elif self.settings == "atx_closed":
            if not re.match(self.ratxc, t):
                ret[s] = "expected atx_closed"
        elif self.settings == "setext":
            if not re.match(self.rsetext, t):
                ret[s] = "expected setext"
        elif self.settings == "any":
            if re.match(self.ratx, t):
                if re.match(self.ratxc, t):
                    self.settings = "atx_closed"
                else:
                    self.settings = "atx"
                return self.test(text, s, e)
            elif re.match(self.rsetext, t):
                self.settings = "setext"
                return self.test(text, s, e)
        return ret


class md004(mddef):
    flag = re.MULTILINE
    desc = "Unordered list style"
    locator = r"^([ ]{0,3})(?!(?:\-(?:[ \t]*\-){2,}|\*(?:[ \t]*\*){2,}|_(?:[ \t]*_){2,})[ \t]*$)[*+-](?=\s)"
    eol = r"^(?=\S)"
    gid = 1
    lastSym = None
    lastpos = -1

    def __init__(self, settings, view):
        super().__init__(settings, view)
        self.lvs = [None, None, None]

    def test(self, text, s, e):
        if self.lastpos > s:
            return {}
        self.lastpos = e

        ret = {}
        lvstack = []
        basenspaces = e - s
        sym = text[e : e + 1]
        ans, exp = self.testsingle(sym)
        if ans is None:
            ans, exp = self.testcyc(sym, -1)
            if ans is False:
                ret[e] = f"{exp} expected, {sym} found"
        elif ans is False:
            ret[e] = f"{exp} expected, {sym} found"

        rest = text[e + 1 :]
        mr = re.search(self.eol, rest, re.MULTILINE)
        end = mr.start(0) if mr else len(rest)
        block = rest[:end]
        mrs = re.finditer(r"^(\s*)([*\-+])\s+", block, re.MULTILINE)
        for mr in mrs:
            self.lastpos = e + 1 + mr.end(0)
            sym = mr.group(2)
            ans, exp = self.testsingle(sym)
            if ans is None:
                # cyclic or any
                nspaces = len(mr.group(1))
                if nspaces < basenspaces:
                    lv = 0
                elif nspaces == basenspaces:
                    lv = -1
                else:
                    while len(lvstack) > 0:
                        n = lvstack.pop()
                        if n < nspaces:
                            lvstack.append(n)
                            break
                    lv = len(lvstack)
                    lvstack.append(nspaces)
                ans, exp = self.testcyc(sym, lv)
                if ans is False:
                    ret[e + 1 + mr.start(2)] = f"{exp} expected, {sym} found"
            else:
                if not ans:
                    ret[e + 1 + mr.start(2)] = f"{exp} expected, {sym} found"
        return ret

    def testsingle(self, sym):
        if self.settings == "asterisk":
            return (sym == "*", "*")
        if self.settings == "plus":
            return (sym == "+", "+")
        if self.settings == "dash":
            return (sym == "-", "-")
        if self.settings == "single":
            if self.lastSym:
                return (self.lastSym == sym, self.lastSym)
            else:
                self.lastSym = sym
                return (True, None)
        return (None, None)

    def testcyc(self, sym, lv):
        if self.settings == "cyclic":
            if self.lvs[lv]:
                return (self.lvs[lv] == sym, self.lvs[lv])
            else:
                if sym not in self.lvs:
                    self.lvs[lv] = sym
                    return (True, None)
                else:
                    return (False, None)
        if self.settings == "any":
            if self.lvs[lv]:
                return self.lvs[lv] == sym
            else:
                self.lvs[lv] = sym
                return (True, None)
        return (None, None)


class md005(mddef):
    flag = re.MULTILINE
    desc = "Inconsistent indentation for list items at the same level"
    locator = r"^([ ]{0,3})(?!(?:\-(?:[ \t]*\-){2,}|\*(?:[ \t]*\*){2,}|_(?:[ \t]*_){2,})[ \t]*$)[*+-](?=\s)"
    eol = r"^(?=\S)"
    gid = 1
    lastpos = -1

    def __init__(self, settings, view):
        super().__init__(settings, view)
        self.lvs = {}

    def spacecheck(self, lv, nspaces):
        if lv in self.lvs:
            if self.lvs[lv] != nspaces:
                return (False, self.lvs[lv])
        else:
            self.lvs[lv] = nspaces
        return (True, nspaces)

    def test(self, text, s, e):
        # print(self.lastpos)
        if self.lastpos > s:
            return {}
        self.lastpos = e

        ret = {}
        lvstack = []
        # sym = text[e:e + 1]
        nspaces = e - s
        basenspaces = e - s
        ans, exp = self.spacecheck(-1, nspaces)
        if not ans:
            ret[s] = f"{exp} expected, {nspaces} found"

        rest = text[e + 1 :]
        mr = re.search(self.eol, rest, re.MULTILINE)
        end = mr.start(0) if mr else len(rest)
        block = rest[:end]
        # print('====')
        # print(block)
        # print('====')
        mrs = re.finditer(r"^( *)([*\-+])\s+", block, re.MULTILINE)
        for mr in mrs:
            # print('----')
            # print(mr.group(2))
            # print('----')
            self.lastpos = e + 1 + mr.end(0)
            # sym = mr.group(2)
            nspaces = len(mr.group(1))
            if nspaces < basenspaces:
                lv = 0
            elif nspaces == basenspaces:
                lv = -1
            else:
                while len(lvstack) > 0:
                    n = lvstack.pop()
                    if n < nspaces:
                        lvstack.append(n)
                        break
                lv = len(lvstack)
                lvstack.append(nspaces)
            ans, exp = self.spacecheck(lv, nspaces)
            if ans is False:
                ret[e + 1 + mr.start(2)] = f"{exp} expected, {nspaces} found"
        return ret


class md006(mddef):
    flag = re.MULTILINE
    desc = "Consider starting bulleted lists at the beginning of the line"
    locator = r"^([ ]{0,3})(?!(?:\-(?:[ \t]*\-){2,}|\*(?:[ \t]*\*){2,}|_(?:[ \t]*_){2,})[ \t]*$)[*+-](?=\s)"
    eol = r"^(?=\S)"
    gid = 1
    lastpos = -1

    def test(self, text, s, e):
        # print(self.lastpos)
        if self.lastpos > s:
            return {}
        self.lastpos = e

        ret = {}
        # lvstack = []
        # sym = text[e:e + 1]
        nspaces = e - s
        if nspaces > 0:
            ret[s] = f"{nspaces} found"

        rest = text[e + 1 :]
        mr = re.search(self.eol, rest, re.MULTILINE)
        end = mr.start(0) if mr else len(rest)
        block = rest[:end]
        # print('====')
        # print(block)
        # print('====')
        mrs = re.finditer(r"^(\s*)([*\-+])\s+", block, re.MULTILINE)
        for mr in mrs:
            # print('----')
            # print(mr.group(2))
            # print('----')
            self.lastpos = e + 1 + mr.end(0)
        return ret


class md007(mddef):
    flag = re.MULTILINE
    desc = "Unordered list indentation"
    locator = r"^([ ]{0,3})(?!(?:\-(?:[ \t]*\-){2,}|\*(?:[ \t]*\*){2,}|_(?:[ \t]*_){2,})[ \t]*$)[*+-](?=\s)"
    eol = r"^(?=\S)"
    gid = 1
    lastpos = -1

    def __init__(self, settings, view):
        if settings == 0:
            self.settings = view.settings().get("tab_size", 4)
        else:
            self.settings = settings

    def spacecheck(self, nspaces):
        return (nspaces % self.settings == 0, f"{self.settings}*n")

    def test(self, text, s, e):
        # print(self.lastpos)
        if self.lastpos > s:
            return {}
        self.lastpos = e

        ret = {}
        nspaces = e - s
        ans, exp = self.spacecheck(nspaces)
        if not ans:
            ret[s] = f"{exp} expected, {nspaces} found"

        rest = text[e + 1 :]
        mr = re.search(self.eol, rest, re.MULTILINE)
        end = mr.start(0) if mr else len(rest)
        block = rest[:end]
        # print('====')
        # print(block)
        # print('====')
        mrs = re.finditer(r"^( *)([*\-+])\s+", block, re.MULTILINE)
        for mr in mrs:
            # print('----')
            # print(mr.group(2))
            # print('----')
            self.lastpos = e + 1 + mr.end(0)
            nspaces = len(mr.group(1))
            ans, exp = self.spacecheck(nspaces)
            if ans is False:
                ret[e + 1 + mr.start(2)] = f"{exp} expected, {nspaces} found"
        return ret


class md009(mddef):
    flag = re.MULTILINE
    desc = "Trailing spaces"
    locator = r" +$"

    def test(self, text, s, e):
        return {s: f"{e - s} spaces"}


class md010(mddef):
    flag = re.MULTILINE
    desc = "Hard tabs"
    locator = r"\t"

    def test(self, text, s, e):
        return {s: "hard tab found"}


class md011(mddef):
    flag = re.MULTILINE
    desc = "Reversed link syntax"
    locator = r"\(.*?\)\[.*?\]"

    def test(self, text, s, e):
        return {s: "reversed link syntax found"}


class md012(mddef):
    desc = "Multiple consecutive blank lines"
    locator = r"\n{3,}"

    def test(self, text, s, e):
        return {s + 1: f"{e - s - 1} blank lines"}


class md013(mddef):
    flag = re.MULTILINE
    desc = "Line length"
    locator = r"^.+$"

    def __init__(self, settings, view):
        if settings == 0:
            self.settings = view.settings().get("wrap_width", 80)
        else:
            self.settings = settings

    def test(self, text, s, e):
        t = text[s:e]
        if not re.match(r"^[ ]*[>\+\-\*].+$", t) and e - s > self.settings:
            return {s: f"{e - s} characters"}
        return {}


class md018(mddef):
    flag = re.MULTILINE
    desc = "No space after hash on atx style header"
    locator = r"^#{1,6}(?![#\s]).*(?<!#)$"

    def test(self, text, s, e):
        return {s: "no space"}


class md019(mddef):
    flag = re.MULTILINE
    desc = "Multiple spaces after hash on atx style header"
    locator = r"^#{1,6}(?=\s{2,}).*(?<!#)$"

    def test(self, text, s, e):
        return {s: "too many spaces"}


class md020(mddef):
    flag = re.MULTILINE
    desc = "No space inside hashes on closed atx style header"
    locator = r"^(#{1,6}(?=[ \t]))(.*?)(#+)$"
    gid = 2

    def test(self, text, s, e):
        t = text[s:e]
        if t[0] != " ":
            return {s: "no space on the left"}
        elif t[-1] != " ":
            return {s: "no space on the right"}
        return {}


class md021(mddef):
    flag = re.MULTILINE
    desc = "Multiple spaces inside hashes on closed atx style header"
    locator = r"(#{1,6}(?=[ \t]))(.*?)(#+)"
    gid = 2

    def test(self, text, s, e):
        t = text[s:e]
        if len(t) > 1 and ((t[0] == " " and t[1] == " ") or (t[-1] == " " and t[-2] == " ")):
            return {s: "too many spaces"}
        return {}


class md022(mddef):
    flag = re.MULTILINE
    desc = "Headers should be surrounded by blank lines"
    locator = r"^(?:#{1,6}[ \t]+[^\n]*|(?:\S[^\n]*\n)+?(?:-+|=+))$"

    def test(self, text, s, e):
        if s > 1 and text[s - 2] != "\n":
            return {s: "blank line required before this line"}

        if e < len(text) - 2 and text[e + 1] != "\n":
            return {s: "blank line required after this line"}
        return {}


class md023(mddef):
    flag = re.MULTILINE
    desc = "Headers must start at the beginning of the line"
    locator = r"^([ \t]+#{1,6}[ \t]+[^\n]*|(?:[ \t]+\S[^\n]*\n)+?[ \t]+(?:-+|=+))$"

    def is_inside_code_block(self, text, s, e):
        def calculate_intendation(text, position):
            return max(0, position - text.rfind("\n", 0, position) - 1)

        keyword = "```"
        block_s = text.rfind(keyword, 0, s - 1)
        block_e = text.find(keyword, e)
        block_s_intendation = calculate_intendation(text, block_s)
        block_e_intendation = calculate_intendation(text, block_e)
        return block_s >= 0 and block_e > block_s and block_s_intendation == block_e_intendation

    def test(self, text, s, e):
        if self.is_inside_code_block(text, s, e):
            return {}

        numws = 0
        for c in text:
            if c not in " \t":
                break
            numws += 1

        return {s: f"{numws} spaces found"}


class md024(mddef):
    flag = re.MULTILINE
    desc = "Multiple headers with the same content"
    locator = r"^(?:#{1,6}[ \t]+[^\n]*|(?:\S[^\n]*\n)+?(?:-+|=+))$"

    ratx = r"^(#{1,6})[ \t]+(.*?)[ \t]*$"
    ratxc = r"^(#{1,6})[ \t]+(.*?)[ \t]+(#+)$"
    rsetext = r"^(\S[^\n]*\n)+?(-+|=+)$"

    def __init__(self, settings, view):
        super().__init__(settings, view)
        self.storage = []

    def test(self, text, s, e):
        ret = {}
        title = text[s:e]
        if mr := re.match(self.rsetext, title):
            title = mr.group(1)[:-1]
        elif (mr := re.match(self.ratxc, title)) or (mr := re.match(self.ratx, title)):
            title = mr.group(2)
        if title in self.storage:
            ret[s] = f"{title} duplicated"
        else:
            self.storage.append(title)
        return ret


class md025(mddef):
    flag = re.MULTILINE
    desc = "Multiple top level headers in the same document"
    locator = r"^(?:#[ \t].*|(?:\S[^\n]*\n)+?=+)$"
    count = 0

    def test(self, text, s, e):
        ret = {}
        self.count += 1
        if self.count > 1:
            ret[s] = f"{self.count} found"
        return ret


class md026(mddef):
    flag = re.MULTILINE
    desc = "Trailing punctuation in header"
    locator = r"^(?:#{1,6}[ \t]+[^\n]*|(?:\S[^\n]*\n)+?(?:-+|=+))$"

    ratx = r"^(#{1,6})[ \t]+(.*?)[ \t]*$"
    ratxc = r"^(#{1,6})[ \t]+(.*?)[ \t]+(#+)$"
    rsetext = r"^(\S[^\n]*\n)+?(-+|=+)$"

    def test(self, text, s, e):
        ret = {}
        title = text[s:e]
        if mr := re.match(self.rsetext, title):
            title = mr.group(1)[:-1]
        elif (mr := re.match(self.ratxc, title)) or (mr := re.match(self.ratx, title)):
            title = mr.group(2)
        if len(title) > 0 and title[-1] in self.settings:
            ret[s] = f"{title[-1]} found"
        return ret


class md027(mddef):
    flag = re.MULTILINE
    desc = "Multiple spaces after blockquote symbol"
    locator = r"^ {0,4}> {2,}"
    list_indent = 0

    def test(self, text, s, e):
        ret = {}
        match = re.search(r"^ {0,4}>( {2,}(?:[-+*]|[0-9]+\.)\s)", text[s : s + 100])
        if match:
            self.list_indent = len(match.group(1))
            print("indent", self.list_indent)
        elif e - s - 1 != self.list_indent:
            ret[s] = "too many spaces"
        return ret


class md028(mddef):
    flag = re.MULTILINE
    desc = "Blank line inside blockquote"
    locator = r"^ {0,4}>.*$"
    lastQuoteEnd = None

    def test(self, text, s, e):
        ret = {}
        if self.lastQuoteEnd and re.match(r"^(\n *){2,}$", text[self.lastQuoteEnd : s]):
            ret[self.lastQuoteEnd] = "found one"
        self.lastQuoteEnd = e
        return ret


class md029(mddef):
    flag = re.MULTILINE
    desc = "Ordered list item prefix"
    locator = r"^ {0,3}([0-9]+)\.(?=\s)"
    gid = 1
    eol = r"^\s*$"
    lastpos = -1

    def test(self, text, s, e):
        if self.lastpos > s:
            return {}
        self.lastpos = e

        sym = text[s:e]
        if self.settings == "any":
            if sym == "1":
                style = None
            else:
                style = "ordered"
        elif self.settings == "one":
            style = "one"
        elif self.settings == "ordered":
            style = "ordered"

        rest = text[e + 1 :]
        mr = re.search(self.eol, rest, re.MULTILINE)
        end = mr.start(0) if mr else len(rest)
        block = rest[:end]
        mrs = re.finditer(r"^ {0,3}([0-9]+)\.(?=\s)", block, re.MULTILINE)
        lastSym = sym
        ret = {}
        for mr in mrs:
            self.lastpos = e + 1 + mr.end(0)
            sym = mr.group(1)
            if style is None:
                if sym == "1":
                    style = "one"
                else:
                    style = "ordered"

            if style == "one":
                if sym != "1":
                    ret[mr.start(1) + e + 1] = f"{sym} found, '1' expected"
            else:
                if int(sym) != int(lastSym) + 1:
                    ret[mr.start(1) + e + 1] = f"{sym} found, '{int(lastSym) + 1}' expected"
                lastSym = sym
        return ret


class md030(mddef):
    flag = re.MULTILINE
    desc = "Ordered list item prefix"
    locator = r"^ {0,3}(([0-9]+\.)|[*+-])(?=\s)"
    gid = 1

    def test(self, text, s, e):
        sym = text[s:e]
        mr = re.match(r"[0-9]+\.", sym)
        if mr:
            single = self.settings["ol_single"]
            multi = self.settings["ol_multi"]
        else:
            single = self.settings["ul_single"]
            multi = self.settings["ul_multi"]
        nspaces = 0
        p = e
        while text[p] == " ":
            p += 1
            nspaces += 1
        while text[p] != "\n" and text[p] != "\r":
            p += 1
        ret = {}
        is_multi = (len(text) >= p + 2) and (text[p + 1] in "\r\n")
        against_value = multi if is_multi else single
        if against_value != nspaces:
            ret[e] = f"{nspaces} spaces found, {against_value} expected"
        return ret
