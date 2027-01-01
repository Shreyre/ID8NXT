"""Check which claims in an AI answer are backed by a reference document.

python checker.py                          run the example cases
python checker.py reference.txt answer.txt check your own files
"""
import json
import re
import sys
from pathlib import Path

PARTIAL_AT = 0.5      # share of a claim's words found in one policy sentence
CONTRADICT_AT = 0.8   # higher: only call a conflict when both are clearly on the same subject

# "customer" is here because policies say "customers may" where answers say "you can".
STOP = set("""a an the this that these those is are was were be been being do does did have has had
    can could may might will would shall should i you your we our us they their it its he she
    customer customers of to in on at for from by with within as and or so then also
    there which who yes please""".split())
NEGATIONS = {"not", "no", "never", "non", "without", "neither", "nor"}
# Ignored when scoring, but "we pay" must not pass as "customers pay".
ACTORS = {"we": "we", "you": "the customer", "customer": "the customer", "customers": "the customer"}
NUMBERS = {w: str(n) for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), 1)}


def stem(word):
    """Crude: makes return/returns/returned equal. It only has to be consistent, not pretty."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    for suffix in ("able", "ing", "ed", "es", "s", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[:-len(suffix)]
            break
    return word[:-1] if len(word) > 3 and word[-1] == word[-2] else word


# Words that narrow a rule. An answer that drops one overstates what the policy promises.
CONDITIONS = {stem(w): w for w in """only unless except but if must before after over under least
    business unopened unused undamaged original""".split()}


def split_claims(text):
    text = re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", "", text)  # bullets and list numbers
    parts = re.split(
        r"(?<=[.!?])\s+(?=[^a-z\s])"  # not before lowercase, so "9 a.m. to 5 p.m." stays whole
        r"|[;\n]+"
        # Only split "and"/"but" before a new subject, so "name and address" stays whole.
        r"|,?\s+(?:and|but)\s+(?=(?:you|we|it|they|customers)\b)", text)
    return [p.strip() for p in parts if re.search(r"\w", p)]


def parse(sentence):
    """Return ({stem: word}, {(number, unit stem): text}, is it negative?, who acts)."""
    s = sentence.lower().replace("’", "'")
    s = s.replace("won't", "will not").replace("can't", "can not").replace("cannot", "can not")
    s = s.replace("n't", " not")
    s = re.sub(r"\b([ap])\.m\b\.?", r"\1m", s)
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    s = re.sub(r"\$\s*(\d+(?:\.\d+)?)", r"\1 dollar ", s).replace("%", " percent ")
    tokens = [NUMBERS.get(t, t) for t in re.findall(r"\d+(?:\.\d+)?|[a-z]+", s)]

    words, quantities, units = {}, {}, set()
    for i, token in enumerate(tokens):
        if token[0].isdigit():
            # Look past "to 5 business" so both ends of "3 to 5 business days" get the unit.
            j = i + 1
            while j < len(tokens) and (tokens[j][0].isdigit() or tokens[j] in ("to", "or", "business")):
                j += 1
            unit = tokens[j] if j < len(tokens) and tokens[j] not in STOP else ""
            units.add(j)
            number = token.rstrip("0").rstrip(".") if "." in token else token
            quantities[number, stem(unit)] = f"{number} {unit}".strip()
        elif i not in units and token not in STOP and token not in NEGATIONS:
            words[stem(token)] = token
    actors = {ACTORS[t] for t in tokens if t in ACTORS}
    return words, quantities, bool(NEGATIONS & set(tokens)), actors


def clauses(sentence):
    """The whole sentence plus its and/but parts, so that in "parking costs $12 and cannot be
    reserved" the "cannot" does not count against the price."""
    return re.split(r"\b(?:and|but)\b", sentence) + [sentence]


def compare(claim, clause, sentence):
    """Judge one claim against one policy clause. Returns (score, verdict, reason)."""
    words, quantities, negative, actors = parse(claim)
    ref_words, ref_quantities, ref_negative, ref_actors = parse(clause)
    if not words and not quantities:
        return 0, "unsupported", "nothing specific enough to check"

    # A word after a number may not be a unit ("under 5 stay free"), so let it match as a word too.
    missing_words = words.keys() - ref_words.keys() - {unit for _, unit in ref_quantities}
    missing_quantities = quantities.keys() - ref_quantities.keys()
    # Score on words; a bare "30 days." has none, so fall back to its numbers.
    score = (1 - len(missing_words) / len(words) if words
             else 1 - len(missing_quantities) / len(quantities))

    if score >= CONTRADICT_AT:
        if negative != ref_negative:
            return score, "contradicted", f"policy says {'not' if ref_negative else 'yes'}, answer says the opposite"
        for number, unit in sorted(missing_quantities):
            others = [text for (_, u), text in ref_quantities.items() if u == unit]
            if others:
                return score, "contradicted", f"answer says {quantities[number, unit]}, policy says {', '.join(others)}"

    problems = []
    missing = sorted(words[w] for w in missing_words) + sorted(quantities[q] for q in missing_quantities)
    if missing:
        problems.append("not in this policy sentence: " + ", ".join(missing))
    # Look for conditions in the whole sentence: "..., but not if opened" still limits the first half.
    sentence_words = parse(sentence)[0].keys()
    dropped = sorted(CONDITIONS[w] for w in (sentence_words - words.keys()) & CONDITIONS.keys())
    if dropped:
        problems.append("drops the policy's condition: " + ", ".join(dropped))
    if actors and ref_actors and not actors & ref_actors:
        problems.append(f"answer says {actors.pop()}, policy says {ref_actors.pop()}")

    if score < PARTIAL_AT:
        return score, "unsupported", "no policy sentence covers this"
    if problems or negative != ref_negative:
        return score, "partial", "; ".join(problems) or "wording is negated differently"
    return score, "supported", "every word and number found"


def check(reference, answer):
    """Return one {claim, verdict, evidence, reason} per claim in the answer."""
    policy = split_claims(reference)
    rank = ["unsupported", "contradicted", "partial", "supported"]
    results = []
    for claim in split_claims(answer):
        # Closest sentence wins. On a tie take the kinder verdict: another sentence backs the claim.
        (_, verdict, reason), evidence = max(
            ((compare(claim, clause, sentence), sentence)
             for sentence in policy or [""] for clause in clauses(sentence)),
            key=lambda r: (r[0][0], rank.index(r[0][1])))
        results.append({"claim": claim, "verdict": verdict, "reason": reason,
                        "evidence": "" if verdict == "unsupported" else evidence})
    return results


def show(results):
    for r in results:
        print(f"  [{r['verdict'].upper()}] {r['claim']}")
        print(f"      why:    {r['reason']}")
        if r["evidence"]:
            print(f"      policy: {r['evidence']}")


def run_cases():
    data = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    print(f"POLICY\n{data['reference']}\n")
    failures = 0
    for case in data["cases"]:
        results = check(data["reference"], case["answer"])
        ok = [r["verdict"] for r in results] == case["expected"]
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {case['name']} (expected: {', '.join(case['expected'])})")
        show(results)
        print()
    print(f"{len(data['cases']) - failures} of {len(data['cases'])} cases as expected")
    return 1 if failures else 0


def main(args):
    sys.stdout.reconfigure(errors="replace")  # old Windows consoles crash on characters like "•"
    if not args:
        return run_cases()
    if len(args) != 2:
        print(__doc__)
        return 2
    try:
        # utf-8-sig also accepts the BOM that Windows editors add.
        reference, answer = (Path(a).read_text(encoding="utf-8-sig") for a in args)
    except (OSError, UnicodeDecodeError) as error:
        print(f"Cannot read input: {error}", file=sys.stderr)
        return 2
    show(check(reference, answer))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
