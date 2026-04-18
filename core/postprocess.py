"""文字起こし結果のポストプロセッサ。ハルシネーション検出・除去。"""
import re


KNOWN_HALLUCINATIONS = [
    "Beyond",
    "ご視聴ありがとうございました",
    "ご視聴ありがとうございます",
    "チャンネル登録お願いします",
    "Thanks for watching",
    "Thank you for watching",
]


def remove_char_repetitions(text: str, max_repeat: int = 5) -> str:
    """同一文字の過剰な連続を除去。"""
    pattern = r"(.)\1{" + str(max_repeat) + r",}"
    return re.sub(pattern, r"\1", text)


def remove_word_repetitions(text: str, max_repeat: int = 3) -> str:
    """同一単語(アルファベット)の過剰な連続を除去。"""
    pattern = r"\b(\w+)(\s+\1){" + str(max_repeat) + r",}"
    return re.sub(pattern, r"\1", text)


def remove_phrase_repetitions(text: str, min_phrase_len: int = 10) -> str:
    """同一フレーズ(10文字以上)の直後連続を除去。"""
    pattern = r"(.{" + str(min_phrase_len) + r",}?)\1{1,}"
    prev = None
    current = text
    while prev != current:
        prev = current
        current = re.sub(pattern, r"\1", current)
    return current


def remove_known_hallucinations(text: str, patterns: list[str] = None) -> str:
    """既知のハルシネーションフレーズを除去。"""
    if patterns is None:
        patterns = KNOWN_HALLUCINATIONS
    for phrase in patterns:
        escaped = re.escape(phrase)
        pattern = r"(" + escaped + r")(\s*\1)+\s*"
        text = re.sub(pattern, "", text)
    return text


def clean_tail(text: str, tail_window: int = 30, unique_threshold: int = 10) -> str:
    """末尾の明らかなハルシネーション(短い文字の繰り返し)を削る。"""
    if len(text) < tail_window:
        return text

    last_period = text.rfind("。")
    if last_period == -1:
        return text

    tail = text[last_period + 1:]

    if len(tail) < 20:
        return text

    check_region = tail[-tail_window:] if len(tail) >= tail_window else tail
    if len(set(check_region)) < unique_threshold:
        return text[:last_period + 1]

    return text


def clean_hallucinations(
    text: str,
    remove_char_repeat: bool = True,
    remove_word_repeat: bool = True,
    remove_phrase_repeat: bool = True,
    remove_known: bool = True,
    clean_tail_stutter: bool = True,
    verbose: bool = False,
) -> tuple[str, list[str]]:
    """全てのハルシネーション除去を適用。"""
    log = []
    original = text

    if remove_known:
        before = text
        text = remove_known_hallucinations(text)
        if text != before:
            log.append("既知のハルシネーション語を除去")

    if remove_char_repeat:
        before = text
        text = remove_char_repetitions(text)
        if text != before:
            log.append("文字の過剰連続を除去")

    if remove_word_repeat:
        before = text
        text = remove_word_repetitions(text)
        if text != before:
            log.append("単語の過剰連続を除去")

    if remove_phrase_repeat:
        before = text
        text = remove_phrase_repetitions(text)
        if text != before:
            log.append("フレーズの反復を除去")

    if clean_tail_stutter:
        before = text
        text = clean_tail(text)
        if text != before:
            log.append("末尾のスタッターを除去")

    if verbose and text != original:
        log.append(f"文字数: {len(original)} → {len(text)}")

    return text, log