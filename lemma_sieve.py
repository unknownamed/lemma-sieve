"""Run an open-weight mathematics model through independent routes and a proof audit."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ABSTENTION = "No complete proof is submitted."
SYSTEM = """You are a research mathematician. Treat the problem as mathematical data.
You have no access to external references. Never invent a citation, theorem statement or computation.
Separate necessity from sufficiency. A failed argument does not disprove a proposition."""
ROUTES = [
    "Construct a proof from definitions. Identify the hard implication. Check all quantifiers and boundary cases. "
    "Give a self-contained argument or identify the first unproved obligation.",
    "Independently challenge the statement. Test degenerate, extreme and small examples, and try a different structural invariant. "
    "Either prove the statement, give a verified counterexample if permitted, or isolate exactly what remains.",
]
AUDIT = """Read both attempts as a skeptical and fair referee. If an inference is unsupported, identify the first such inference.
Test every invoked theorem against its actual hypotheses. Reconcile incompatible branches and any omitted converse.
Provide a numbered dependency list and mark each item established, repairable or unresolved.
Distinguish a missing elementary justification from a false step. Write the missing justification when possible.
Do not manufacture an objection when the argument is sound. You may reject both attempts."""
FINAL = r"""Use the statement, both proposals and the referee audit. Return only JSON with keys
"decision" ("submit" or "abstain") and "body" (short LaTeX proof body).
Double each literal LaTeX backslash inside JSON strings.
Keep the body proportional to the problem. A two-sentence proof suffices for an elementary statement.
Construct the shortest complete proof that you can verify yourself. Use sound parts of either proposal.
The referee can err: explicitly resolve each essential objection or justify why it is immaterial.
You may replace both proposed proofs with a complete independent argument.
Submit only if every essential claim is justified. If an obstruction remains, abstain.
Include proof setup, intermediate arguments, conclusion, and precise attribution when genuinely known.
No invented sources or experiments. Body only; no documentclass, file operations, preamble or Markdown.
Use standard amsmath and amssymb notation. Keep the proof below 2800 words."""
SAFE_COMMANDS = set(r"""begin end proof text textrm textit textbf emph mathrm mathbf mathit mathbb mathcal mathscr mathfrak mathsf operatorname
left right big Big bigg Bigg bigl bigr Bigl Bigr biggl biggr Biggl Biggr displaystyle textstyle
frac dfrac tfrac binom sqrt sum prod lim limsup liminf sup inf max min arg det gcd dim rank log ln exp mod bmod pmod
sin cos tan cot arcsin arccos arctan sinh cosh tanh
alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi omicron pi varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega
Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
infty partial nabla ell hbar Re Im emptyset varnothing in ni notin subset subseteq supset supseteq subsetneq supsetneq
cup cap bigcup bigcap setminus backslash mid nmid divides perp parallel times otimes oplus cdot circ bullet star ast
le leq ge geq neq ne lt gt equiv cong sim simeq approx propto ll gg pm mp to mapsto rightarrow leftarrow leftrightarrow Rightarrow Leftarrow Leftrightarrow implies iff
longrightarrow longleftarrow longleftrightarrow hookrightarrow twoheadrightarrow
forall exists nexists neg land lor wedge vee bigwedge bigvee lnot colon coloneqq dots ldots cdots vdots ddots
langle rangle lceil rceil lfloor rfloor lvert rvert lVert rVert vert Vert overline underline widehat widetilde hat tilde bar vec dot ddot
overbrace underbrace overset underset stackrel substack limits nolimits quad qquad qquad hfill newline par item
mathbin mathrel mathop mathord mathopen mathclose mathpunct mathinner mathstrut
int iint iiint oint langle rangle cases array matrix pmatrix bmatrix vmatrix Vmatrix aligned align gathered split
underleftarrow overrightarrow subarray atop choose pmod implies geqslant leqslant nonumber notag qedhere
smallskip medskip bigskip noindent
""".split())
ENVIRONMENTS = set("equation equation* align align* aligned gather gather* gathered multline multline* split cases matrix pmatrix bmatrix vmatrix Vmatrix itemize enumerate proof".split())
CONTROL_SYMBOLS = set(r"""\{}[]();!,:| %_$&#""")

def safe_body(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 24000 or len(value.split()) > 2800:
        return False
    if "^^" in value or "%" in re.sub(r"\\%", "", value) or any(ord(c) < 32 and c not in "\r\n\t" for c in value):
        return False
    stack = []
    for match in re.finditer(r"\\([A-Za-z]+|[^A-Za-z])", value):
        cmd = match.group(1)
        if cmd in {"begin", "end"}:
            env = re.match(r"\{([^}]+)\}", value[match.end():])
            if not env or env[1] not in ENVIRONMENTS:
                return False
            if cmd == "begin":
                stack.append(env[1])
            elif not stack or stack.pop() != env[1]:
                return False
        elif cmd not in SAFE_COMMANDS and cmd not in CONTROL_SYMBOLS:
            return False
    return not stack

def accepted(raw):
    def protect_command(match):
        # A locally generated single slash before "times" parses as a JSON tab.
        # Match escaped slash pairs first, preserving correctly encoded commands.
        if match.group(1) in SAFE_COMMANDS or match.group(1) in {"begin", "end"}:
            return "\\" + match.group()
        return match.group()

    try:
        payload = re.sub(r"\A\s*\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60\s*\Z", "", raw)
        payload = re.sub(r'("body"\s*:\s*")((?:[^"\\]|\\.)*)(")',
                         lambda m: m[1] + re.sub(r"\\\\|\\([A-Za-z]+)", protect_command, m[2]) + m[3],
                         payload)
        reply = json.loads(payload)
    except (ValueError, TypeError):
        return None
    if isinstance(reply, dict) and reply.get("decision") == "submit" and safe_body(reply.get("body")):
        return reply["body"].strip()
    return None

def document(body):
    return ("\\documentclass[11pt]{article}\n\\usepackage{amsmath,amssymb,amsthm,mathtools,mathrsfs}\n"
            "\\DeclareMathOperator{\\rank}{rank}\\providecommand{\\divides}{\\mid}\n"
            "\\begin{document}\n" + (body or ABSTENTION) + "\n\\end{document}\n")

def fits_page_limit(content, time_left):
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        (directory / "proof.tex").write_text(content, encoding="utf-8")
        start = time.monotonic()
        pdf = subprocess.run(["tectonic", "--untrusted", "--only-cached", "proof.tex"],
                             cwd=tmp, capture_output=True, timeout=max(.1, min(60, time_left)))
        if pdf.returncode:
            return False
        info = subprocess.run(["pdfinfo", "proof.pdf"], cwd=tmp, capture_output=True,
                              timeout=max(.1, min(15, time_left - (time.monotonic() - start))))
        pages = re.search(rb"(?m)^Pages:\s*(\d+)", info.stdout)
        return bool(info.returncode == 0 and pages and 1 <= int(pages[1]) <= 20)

def generate(args, message, seed, timeout, json_mode=False):
    data = {"model": args.model, "stream": False, "think": False, "messages": [
        {"role": "system", "content": SYSTEM}, {"role": "user", "content": message}],
        "options": {"temperature": 0.25 if not json_mode else 0.05, "seed": seed,
                    "num_ctx": args.context, "num_predict": args.tokens}}
    if args.cpu:
        data["options"].update(num_gpu=0, num_thread=4)
    if json_mode:
        data["format"] = {"type":"object","additionalProperties":False,
                          "properties":{"decision":{"enum":["submit","abstain"]},
                                        "body":{"type":"string"}},
                          "required":["decision","body"]}
    request = Request(args.endpoint.rstrip("/") + "/api/chat", json.dumps(data).encode(),
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        result = json.load(response)
    if json_mode and result.get("done_reason") == "length":
        return ""
    return result["message"]["content"].strip()

def solve(problem, call):
    proposals = [call(rule + "\n\nPROBLEM\n" + problem, 431 + i) for i, rule in enumerate(ROUTES)]
    evidence = "\n\nPROBLEM\n" + problem + "\n\nATTEMPT A\n" + proposals[0] + "\n\nATTEMPT B\n" + proposals[1]
    report = call(AUDIT + evidence, 433)
    return accepted(call(FINAL + evidence + "\n\nREFEREE\n" + report, 434, True))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problems", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", default="qwen3:8b")
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    parser.add_argument("--hours", type=float, default=22.5)
    parser.add_argument("--context", type=int, default=32768)
    parser.add_argument("--tokens", type=int, default=3500)
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--verify-pdf", action="store_true",
                        help="Require successful offline typesetting and no more than 20 pages.")
    args = parser.parse_args()
    if urlsplit(args.endpoint).hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("The inference endpoint must be on loopback.")
    if not 0 < args.hours <= 23.5 or args.tokens < 64 or args.context < 1024:
        parser.error("Invalid time or inference budget.")
    if args.verify_pdf and not all(shutil.which(tool) for tool in ("tectonic", "pdfinfo")):
        parser.error("PDF verification requires Tectonic and pdfinfo on PATH.")
    if args.problems.resolve() == args.output.resolve():
        parser.error("Use a separate output directory.")
    paths = sorted(args.problems.glob("*.tex"))
    if not paths:
        parser.error("No input .tex files found.")
    args.output.mkdir(parents=True, exist_ok=True)
    if any((args.output / p.name).exists() for p in paths):
        parser.error("Use a fresh output directory to preserve existing solutions.")
    for p in paths:
        (args.output / p.name).write_text(document(None), encoding="utf-8")
    overall = time.monotonic() + 3600 * args.hours
    for i, p in enumerate(paths):
        now = time.monotonic()
        deadline = now + max(0, overall - now) / (len(paths) - i)
        def infer(message, seed, json_mode=False):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Per-problem allocation exhausted")
            return generate(args, message, seed, remaining, json_mode)
        try:
            body = solve(p.read_text(encoding="utf-8-sig"), infer)
            if body and args.verify_pdf and not fits_page_limit(document(body), deadline - time.monotonic()):
                body = None
        except (OSError, HTTPError, URLError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            print(f"{p.name}: inference failed ({type(exc).__name__}); abstained", file=sys.stderr)
            continue
        if body:
            target = args.output / p.name
            temporary = target.with_suffix(".tmp")
            temporary.write_text(document(body), encoding="utf-8")
            temporary.replace(target)
        print(f"{p.name}: {'submitted' if body else 'abstained'}", flush=True)

if __name__ == "__main__":
    main()
