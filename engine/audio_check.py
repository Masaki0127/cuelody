"""完成した音源の検査。モデルを呼び出さず、入力を一切変更しない。"""
from __future__ import annotations
from i18n import tr

import json
import math
from pathlib import Path
import subprocess
import tempfile
import time

from mm_util import sha

FORMATS = {".wav": "wav", ".ogg": "ogg", ".mp3": "mp3", ".flac": "flac", ".m4a": "mov"}


class SilentAudio(ValueError):
    """Decoded frames exist but there is no measurable signal."""


def _clock(ms):
    minutes, rest = divmod(round(ms), 60000)
    return f"{minutes:02}:{rest // 1000:02}.{rest % 1000:03}"


def _run(exe, args, stdout=subprocess.PIPE):
    try:
        res = subprocess.run([str(exe), *args], stdin=subprocess.DEVNULL, stdout=stdout,
                             stderr=subprocess.PIPE, cwd=exe.parent, timeout=240,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(tr("{0} の実行失敗。実行パス・DLL・期限を確認。{1}", exe.name, exc)) from exc
    if res.returncode:
        raise ValueError(tr("音源のデコード失敗。破損・未完成・形式を確認。")
                         + res.stderr.decode("utf-8", "replace").strip()[:600])
    return res.stdout


def _rhythm(flux, step_ms):
    """対数スペクトルの正方向変化から候補打点と全体テンポを独立推定する。"""
    import numpy as np
    if len(flux) < 4 or flux.max() <= 0:
        return [], None, 0.0
    peaks = np.flatnonzero((flux[1:-1] >= flux[:-2]) & (flux[1:-1] > flux[2:])) + 1
    floor = max(float(np.quantile(flux, .75)), float(flux.max()) * .015)
    hits = []
    for i in peaks:
        if flux[i] < floor:
            continue
        local = flux[max(0, i-24):i+25]
        if flux[i] <= local.mean() + local.std() * .85:
            continue
        if hits and (i - hits[-1]) * step_ms < 45:
            if flux[i] > flux[hits[-1]]:
                hits[-1] = i
        else:
            hits.append(i)
    # FFT窓は後端に時刻を付ける。窓の立ち上がり幅を補償する。
    onsets = [max(0, round(float(i - .5) * step_ms)) for i in hits]
    if len(hits) < 4 or len(flux) * step_ms < 1800:
        return onsets, None, 0.0
    rhythm = flux - flux.mean()
    size = 1 << (2 * len(flux) - 1).bit_length()
    ac = np.fft.irfft(abs(np.fft.rfft(rhythm, n=size)) ** 2, n=size)
    if ac[0] <= 0:
        return onsets, None, 0.0
    ac /= float(ac[0])
    lo, hi = math.ceil(60000 / (220 * step_ms)), math.floor(60000 / (55 * step_ms))
    # 1拍、2拍、3拍相当の周期性を比較。低信頼度や無拍は未計測。
    idx = max(range(lo, hi+1), key=lambda i: ac[i] + .32 * ac[2*i] + .15 * ac[3*i])
    strength = round(float(ac[idx]), 4)
    if strength < .10:
        return onsets, None, strength
    p, q, r = ac[idx-1:idx+2]
    correction = max(-.5, min(.5, .5 * (p-r)/(p+r-2*q))) if p+r != 2*q else 0
    return onsets, round(float(60000 / ((idx + correction)*step_ms)), 2), strength


def _scan(pcm, rate, channels, bits, sections=None):
    import numpy as np
    hop = round(rate * .005)
    window = 4 * hop
    taper = np.hanning(window).astype("float32")
    parts, silences, clips = [], [], []
    profiles = []
    last = np.zeros(window // 2 + 1, dtype="float32")
    tail = np.zeros((window-hop, channels), dtype="float32")
    count = clipped = over = 0
    peak = energy = 0.0
    start = end = None
    top = 1.0 - 2 ** (1 - bits) if 8 <= bits <= 24 else 1.0
    while True:
        raw = np.fromfile(pcm, dtype="<f4", count=400 * hop * channels)
        if not raw.size:
            break
        if not np.isfinite(raw).all() or raw.size % channels:
            raise ValueError(tr("音源のサンプルに欠落または非有限値があります。"))
        data = raw.reshape(-1, channels)
        absmax = np.max(np.abs(data), axis=1)
        peak = max(peak, float(absmax.max()))
        energy += float(np.sum(data * data, dtype=np.float64))
        clipped += int(np.count_nonzero((raw >= top) | (raw <= -1)))
        over += int(np.count_nonzero(np.abs(raw) > 1))
        if absmax.max() >= top and len(clips) < 12:
            clips.append(round((count + int(np.argmax(absmax))) * 1000 / rate))
        active = np.flatnonzero(absmax >= .001)
        if active.size:
            if start is None:
                start = count + int(active[0])
            end = count + int(active[-1]) + 1
        count += len(data)
        pad = -len(data) % hop
        silences.append(np.pad(absmax, (0, pad)).reshape(-1, hop).max(axis=1) < .001)
        full = np.concatenate((tail, np.pad(data, ((0, pad), (0, 0)))))
        tail = full[-(window-hop):]
        # 左右を別々に解析し、逆相のステレオ音でも立ち上がりを検出。
        spectrum = 0
        for channel in range(min(2, channels)):
            frames = np.lib.stride_tricks.sliding_window_view(full[:, channel], window)[::hop]
            spectrum += np.abs(np.fft.rfft(frames * taper, axis=1))
        if sections:
            # 5ms hop. Stereo amplitude spectrum, nominal 50–150Hz vs all non-DC bins.
            power = np.pad(data, ((0, pad), (0, 0))).reshape(-1, hop * channels)
            profiles.append(np.column_stack(((power*power).mean(axis=1),
                                             spectrum[:, 1:4].sum(axis=1), spectrum[:, 1:].sum(axis=1))))
        spectrum = np.log1p(spectrum)
        parts.append(np.maximum(np.diff(spectrum, axis=0, prepend=last[None, :]), 0).sum(axis=1))
        last = spectrum[-1].copy()
    if not count:
        raise ValueError(tr("音源が空です。"))
    if start is None:
        raise SilentAudio(tr("全編が無音です（ピークが −60 dBFS 未満）。"))
    step = hop * 1000 / rate
    onsets, bpm, strength = _rhythm(np.concatenate(parts), step)
    length = round(count * 1000 / rate)
    edges = np.flatnonzero(np.diff(np.r_[False, np.concatenate(silences), False]))
    spans = [[round(i*step), min(length, round(j*step))] for i, j in edges.reshape(-1, 2)
             if (j-i)*step >= 500]
    warnings = [tr("{0}〜{1} 無音候補（−60 dBFS 未満）", _clock(a), _clock(b)) for a, b in spans[:8]]
    if clipped:
        warnings.append(tr("{0} クリッピング候補が計 {1} サンプル。試聴で確認。", _clock(clips[0]), clipped))
    rms = (energy / (count * channels)) ** .5
    result = dict(duration_ms=length, samples=count, sample_rate=rate, channels=channels,
                leading_silence_ms=round(start * 1000 / rate),
                trailing_silence_ms=round((count-end) * 1000 / rate), silence_ms=spans,
                peak_dbfs=round(20 * math.log10(peak), 3), rms_dbfs=round(20 * math.log10(rms), 3),
                clipped_samples=clipped, clip_times_ms=clips, over_samples=over,
                onsets_ms=onsets, bpm=bpm, bpm_autocorrelation=strength, warnings=warnings)
    # Reuse the native-rate PCM. Inspection never reconstructs a model stop
    # from a quiet waveform and never invokes the generator.
    import mm_ending
    start = max(0,count-5*rate)
    pcm.seek(start*channels*4)
    tail = np.fromfile(pcm,dtype="<f4").reshape(-1,channels)
    result["tail"] = mm_ending.measure(tail,rate,start)
    if sections:
        profile = np.concatenate(profiles)
        result["section_stats"] = []
        for row in sections:
            start_ms, end_ms = row["start_ms"], min(length, row["end_ms"])
            block = profile[round(start_ms/step):round(end_ms/step)]
            stats = {}
            if len(block) and end_ms > start_ms:
                starts = sum(start_ms <= t < end_ms for t in onsets)
                stats = dict(rms_dbfs=round(10 * math.log10(max(float(block[:, 0].mean()), 1e-12)), 2),
                             bass_pct=round(float(100 * block[:, 1].sum()/max(block[:, 2].sum(), 1e-12)), 2),
                             onsets_per_second=round(starts * 1000/(end_ms-start_ms), 2),
                             measured_ms=end_ms-start_ms)
            result["section_stats"].append(stats)
    return result


def audio_info(path, ffmpeg, sections=None):
    """音源全編を元のサンプルレートのまま読み、同一性・完結性を検査する。"""
    path, exe = Path(path), Path(ffmpeg)
    demuxer = FORMATS.get(path.suffix.lower())
    if not path.is_absolute() or not demuxer or not path.is_file():
        raise ValueError(tr("存在する WAV・OGG・MP3・FLAC・M4A を絶対パスで指定してください。"))
    if not exe.is_absolute() or not exe.is_file():
        raise ValueError(tr("FFmpeg の絶対パスを設定してください。"))
    probe = exe.with_name("ffprobe" + exe.suffix)
    def signature():
        stat = path.stat()
        return stat.st_size, stat.st_mtime_ns, stat.st_ino
    before = signature()
    if path.suffix.lower() == ".wav":
        with path.open("rb") as f:
            header = f.read(12)
            if header[:4] == b"RIFF":
                claimed = int.from_bytes(header[4:8], "little") + 8
                if claimed > before[0] or claimed < 12:
                    raise ValueError(tr("RIFF のサイズ不一致。WAV の書き出し完了を確認してください。"))
    time.sleep(.25)
    if before != signature():
        raise ValueError(tr("音源が更新中です。書き出し完了後に再試行してください。"))
    args = ["-v", "error", "-protocol_whitelist", "file", "-f", demuxer, "-i", str(path)]
    raw = _run(probe, [*args, "-select_streams", "a:0", "-show_entries",
                       "stream=sample_rate,channels,bits_per_sample,codec_name,duration", "-of", "json"])
    streams = json.loads(raw).get("streams")
    if not streams:
        raise ValueError(tr("音声ストリームがありません。"))
    stream = streams[0]
    rate, channels = int(stream.get("sample_rate", 0)), int(stream.get("channels", 0))
    if rate < 1000 or rate > 768000 or not 1 <= channels <= 64:
        raise ValueError(tr("サンプルレートまたはチャンネル数が不正です。{0} Hz / {1} ch", rate, channels))
    with tempfile.TemporaryFile() as pcm:
        _run(exe, ["-nostdin", "-xerror", *args, "-map", "0:a:0", "-c:a", "pcm_f32le",
                   "-f", "f32le", "pipe:1"], pcm)
        pcm.seek(0)
        result = _scan(pcm, rate, channels, int(stream.get("bits_per_sample", 0)), sections)
    if stream.get("duration") not in (None, "N/A") and demuxer in ("wav", "flac"):
        if abs(float(stream["duration"]) * 1000 - result["duration_ms"]) > 5:
            raise ValueError(tr("音源の宣言長と実デコード長が一致しません。書き出し完了を確認。"))
    result.update(sha256=sha(path), codec=stream["codec_name"])
    if before != signature():
        raise ValueError(tr("検査中に音源が変更されました。再試行してください。"))
    return result
