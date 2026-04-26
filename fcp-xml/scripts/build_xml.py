#!/usr/bin/env python3
"""
Reference implementation for fcp-xml skill.

Builds an OTIO timeline from a clip list and writes an FCP 7 XML (xmeml v5)
file (Final Cut Pro 7 XML, importable by Adobe Premiere Pro, DaVinci Resolve,
and other professional NLEs) with all post-processing fixes:
  1. Sequence children reorder
  2. Video/audio link elements
  3. Basic Motion scale filter (scale-to-fit)
  4. Time Remap (speed) filter — optional per clip
  5. Transition (fade/dissolve) support — optional

Adapt the CLIPS / OUTPUT params to your project.

Usage:
    python3 build_xml.py
"""
import copy
import json
import subprocess
import xml.etree.ElementTree as ET

import opentimelineio as otio
from opentimelineio.opentime import RationalTime, TimeRange

# ====================================================================
# EDIT THESE FOR YOUR PROJECT
# ====================================================================

SEQUENCE_RATE = 30.0       # Must be SMPTE-compatible: 23.976, 24, 25, 29.97, 30, 50, 60
SEQUENCE_WIDTH = 1080
SEQUENCE_HEIGHT = 1920
SEQUENCE_NAME = "my_sequence"
OUTPUT_XML = "/tmp/sequence.xml"

# Each clip:
#   source: absolute path to normalized video file
#   in_s:   start time in source (seconds)
#   out_s:  end time in source (seconds)
#   label:  name shown in the NLE
#   speed:  optional percentage (200 = 2x, 50 = half). Default 100.
CLIPS = [
    # {"source": "/abs/path/to/clip1.mp4", "in_s": 0.0, "out_s": 3.0, "label": "intro"},
    # {"source": "/abs/path/to/clip2.mp4", "in_s": 1.0, "out_s": 4.0, "label": "reaction", "speed": 200},
]

# Optional transitions between clips.
# "between" is a tuple (i, j) of clip indices (clip i ends, clip j starts, transition lives between).
# "duration_s" is how long the transition lasts.
# "kind" is "center" (cross dissolve) or "fade" (fade to black: end-black + start-black pair).
TRANSITIONS = [
    # {"between": (0, 1), "duration_s": 0.5, "kind": "center"},
]


# ====================================================================
# Implementation — usually no need to edit below
# ====================================================================

def probe(path):
    """Return (width, height, duration_seconds) via ffprobe."""
    r = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_streams", "-show_format", path],
        capture_output=True, text=True, check=True,
    )
    data = json.loads(r.stdout)
    vs = next(s for s in data["streams"] if s["codec_type"] == "video")
    return int(vs["width"]), int(vs["height"]), float(data["format"]["duration"])


def build_timeline(clips):
    tl = otio.schema.Timeline(name=SEQUENCE_NAME)
    tl.metadata["fcp_xml"] = {
        "media": {
            "video": {
                "format": {
                    "samplecharacteristics": {
                        "width": str(SEQUENCE_WIDTH),
                        "height": str(SEQUENCE_HEIGHT),
                        "pixelaspectratio": "square",
                        "anamorphic": "FALSE",
                        "fielddominance": "none",
                        "rate": {
                            "timebase": str(int(SEQUENCE_RATE)),
                            "ntsc": "FALSE",
                        },
                    },
                },
            },
        },
    }

    v_track = otio.schema.Track(kind=otio.schema.TrackKind.Video, name="V1")
    a_track = otio.schema.Track(kind=otio.schema.TrackKind.Audio, name="A1")
    tl.tracks.append(v_track)
    tl.tracks.append(a_track)

    rate = SEQUENCE_RATE
    for c in clips:
        c["width"], c["height"], c["total_duration"] = probe(c["source"])
        in_f = round(c["in_s"] * rate)
        out_f = round(c["out_s"] * rate)
        total_f = round(c["total_duration"] * rate)

        # If speed is set, shrink the timeline duration
        speed = c.get("speed", 100)
        src_dur_f = out_f - in_f
        # Source range is unchanged by speed — only timeline placement shrinks.
        # OTIO Clip.source_range uses source frames; the TL duration is derived.
        # For speed effect, we write the source range normally and rely on the
        # speed filter + post-adjusted <start>/<end> in Fix 4.

        media_ref = otio.schema.ExternalReference(
            target_url=f"file://{c['source']}",
            available_range=TimeRange(
                RationalTime(0, rate),
                RationalTime(total_f, rate),
            ),
        )
        source_range = TimeRange(
            RationalTime(in_f, rate),
            RationalTime(src_dur_f, rate),
        )
        for track in (v_track, a_track):
            track.append(otio.schema.Clip(
                name=c["label"],
                media_reference=media_ref,
                source_range=source_range,
            ))

    return tl


def fix_sequence_order(root):
    """Fix 1: Reorder sequence children (name/duration/rate before media)."""
    for seq in root.iter("sequence"):
        children = list(seq)
        order = ["name", "duration", "rate", "in", "out", "timecode", "media"]
        children.sort(
            key=lambda e: order.index(e.tag) if e.tag in order else len(order)
        )
        seq[:] = children


def fix_linking(root):
    """Fix 2: Add <link> elements so video and audio clipitems are linked."""
    for media in root.iter("media"):
        v_track_e = media.find("video/track")
        a_track_e = media.find("audio/track")
        if v_track_e is None or a_track_e is None:
            continue
        video_clips = [c for c in v_track_e if c.tag == "clipitem"]
        audio_refs = [c for c in a_track_e if c.tag == "clipitem"]

        for idx, vclip in enumerate(video_clips):
            vid = vclip.get("id")
            if vid is None:
                continue
            aid = f"{vid}-a1"
            aref = next((c for c in audio_refs if c.get("id") == vid), None)
            if aref is None:
                continue

            aclip = copy.deepcopy(vclip)
            aclip.set("id", aid)
            aclip.attrib.pop("frameBlend", None)

            for fe in aclip.findall("file"):
                for child in list(fe):
                    fe.remove(child)

            st = ET.SubElement(aclip, "sourcetrack")
            ET.SubElement(st, "mediatype").text = "audio"
            ET.SubElement(st, "trackindex").text = "1"

            group = str(idx + 1)
            clip_idx = str(idx + 1)
            for target in (vclip, aclip):
                for old in target.findall("link"):
                    target.remove(old)
                for link_id, mt in ((vid, "video"), (aid, "audio")):
                    link = ET.SubElement(target, "link")
                    ET.SubElement(link, "linkclipref").text = link_id
                    ET.SubElement(link, "mediatype").text = mt
                    ET.SubElement(link, "trackindex").text = "1"
                    ET.SubElement(link, "clipindex").text = clip_idx
                    ET.SubElement(link, "groupindex").text = group

            aref_idx = list(a_track_e).index(aref)
            a_track_e.remove(aref)
            a_track_e.insert(aref_idx, aclip)


def _insert_before_links(clipitem, filter_e):
    insert_at = next((i for i, c in enumerate(clipitem) if c.tag == "link"),
                     len(list(clipitem)))
    clipitem.insert(insert_at, filter_e)


def _build_scale_filter(scale_pct):
    filter_e = ET.Element("filter")
    effect = ET.SubElement(filter_e, "effect")
    ET.SubElement(effect, "name").text = "Basic Motion"
    ET.SubElement(effect, "effectid").text = "basic"
    ET.SubElement(effect, "effectcategory").text = "motion"
    ET.SubElement(effect, "effecttype").text = "motion"
    ET.SubElement(effect, "mediatype").text = "video"
    ET.SubElement(effect, "pproBypass").text = "false"
    p = ET.SubElement(effect, "parameter", authoringApp="PremierePro")
    ET.SubElement(p, "parameterid").text = "scale"
    ET.SubElement(p, "name").text = "Scale"
    ET.SubElement(p, "valuemin").text = "0"
    ET.SubElement(p, "valuemax").text = "1000"
    ET.SubElement(p, "value").text = f"{scale_pct:.4f}"
    return filter_e


def fix_scale(root, clips):
    """Fix 3: Inject Basic Motion scale-to-fit filter on each video clipitem."""
    v_track_e = root.find(".//media/video/track")
    if v_track_e is None:
        return
    video_clips = [c for c in v_track_e if c.tag == "clipitem"]
    for idx, vclip in enumerate(video_clips):
        c = clips[idx]
        w, h = c["width"], c["height"]
        scale_pct = min(SEQUENCE_WIDTH / w, SEQUENCE_HEIGHT / h) * 100.0
        _insert_before_links(vclip, _build_scale_filter(scale_pct))


def _build_speed_filter(speed_pct, media_kind):
    filter_e = ET.Element("filter")
    effect = ET.SubElement(filter_e, "effect")
    ET.SubElement(effect, "name").text = "Time Remap"
    ET.SubElement(effect, "effectid").text = "timeremap"
    ET.SubElement(effect, "effectcategory").text = "motion"
    ET.SubElement(effect, "effecttype").text = "motion"
    ET.SubElement(effect, "mediatype").text = media_kind

    for pid, val, vmin, vmax in [
        ("variablespeed", "0", "0", "1"),
        ("speed", str(speed_pct), "-100000", "100000"),
    ]:
        p = ET.SubElement(effect, "parameter", authoringApp="PremierePro")
        ET.SubElement(p, "parameterid").text = pid
        ET.SubElement(p, "name").text = pid
        ET.SubElement(p, "valuemin").text = vmin
        ET.SubElement(p, "valuemax").text = vmax
        ET.SubElement(p, "value").text = val

    for pid in ("reverse", "frameblending"):
        p = ET.SubElement(effect, "parameter", authoringApp="PremierePro")
        ET.SubElement(p, "parameterid").text = pid
        ET.SubElement(p, "name").text = pid
        ET.SubElement(p, "value").text = "FALSE"

    return filter_e


def fix_speed(root, clips):
    """Fix 4: Inject Time Remap filter and adjust timeline durations for sped clips."""
    for media in root.iter("media"):
        for track_tag, media_kind in (("video", "video"), ("audio", "audio")):
            track_e = media.find(f"{track_tag}/track")
            if track_e is None:
                continue
            clipitems = [c for c in track_e if c.tag == "clipitem"]
            for idx, clipitem in enumerate(clipitems):
                speed = clips[idx].get("speed", 100)
                if speed == 100:
                    continue
                _insert_before_links(clipitem, _build_speed_filter(speed, media_kind))

    # Adjust <start>/<end> on affected clipitems so they take less/more timeline time.
    # The source range (<in>/<out>) is unchanged; only timeline position shrinks/grows.
    for track_tag in ("video", "audio"):
        track_e = root.find(f".//media/{track_tag}/track")
        if track_e is None:
            continue
        cumulative_tl = 0
        clipitems = [c for c in track_e if c.tag == "clipitem"]
        for idx, clipitem in enumerate(clipitems):
            speed = clips[idx].get("speed", 100)
            in_f = int(clipitem.findtext("in"))
            out_f = int(clipitem.findtext("out"))
            src_dur = out_f - in_f
            tl_dur = round(src_dur * 100 / speed)
            clipitem.find("start").text = str(cumulative_tl)
            clipitem.find("end").text = str(cumulative_tl + tl_dur)
            clipitem.find("duration").text = str(tl_dur)  # Note: clip duration is sometimes source length in FCP XML; test
            cumulative_tl += tl_dur


def _build_transition(start_frame, end_frame, alignment):
    t = ET.Element("transitionitem")
    ET.SubElement(t, "start").text = str(start_frame)
    ET.SubElement(t, "end").text = str(end_frame)
    ET.SubElement(t, "alignment").text = alignment
    r = ET.SubElement(t, "rate")
    ET.SubElement(r, "timebase").text = str(int(SEQUENCE_RATE))
    ET.SubElement(r, "ntsc").text = "FALSE"
    effect = ET.SubElement(t, "effect")
    ET.SubElement(effect, "name").text = "Cross Dissolve"
    ET.SubElement(effect, "effectid").text = "Cross Dissolve"
    ET.SubElement(effect, "effectcategory").text = "Dissolve"
    ET.SubElement(effect, "effecttype").text = "transition"
    ET.SubElement(effect, "mediatype").text = "video"
    ET.SubElement(effect, "wipecode").text = "0"
    ET.SubElement(effect, "wipeaccuracy").text = "100"
    ET.SubElement(effect, "startratio").text = "0"
    ET.SubElement(effect, "endratio").text = "0"
    ET.SubElement(effect, "reverse").text = "FALSE"
    return t


def fix_transitions(root, transitions, clips):
    """Fix 5 (optional): Insert <transitionitem> elements between clipitems on the video track."""
    if not transitions:
        return
    v_track_e = root.find(".//media/video/track")
    if v_track_e is None:
        return
    # For each transition, find the junction frame between clip i and clip j
    # and insert a transitionitem centered on it.
    for t in transitions:
        i, j = t["between"]
        rate = SEQUENCE_RATE
        dur_f = round(t["duration_s"] * rate)
        # Look up the end of clip i in the current track state
        clipitems = [c for c in v_track_e if c.tag == "clipitem"]
        if i >= len(clipitems):
            continue
        cut_frame = int(clipitems[i].findtext("end"))
        if t["kind"] == "center":
            # Cross dissolve centered on the cut
            start = cut_frame - dur_f // 2
            end = cut_frame + dur_f // 2
            alignment = "center"
            # Insert one transitionitem at index of clip_j in track
            trans = _build_transition(start, end, alignment)
            # Find position after clip i
            idx_in_track = list(v_track_e).index(clipitems[i]) + 1
            v_track_e.insert(idx_in_track, trans)
        elif t["kind"] == "fade":
            # Fade to black at end of clip i, then fade from black at start of clip j
            trans1 = _build_transition(cut_frame - dur_f, cut_frame, "end-black")
            trans2 = _build_transition(cut_frame, cut_frame + dur_f, "start-black")
            idx_in_track = list(v_track_e).index(clipitems[i]) + 1
            v_track_e.insert(idx_in_track, trans1)
            v_track_e.insert(idx_in_track + 1, trans2)


def main():
    tl = build_timeline(CLIPS)
    otio.adapters.write_to_file(tl, OUTPUT_XML, adapter_name="fcp_xml")
    print(f"OTIO wrote {OUTPUT_XML}")

    tree = ET.parse(OUTPUT_XML)
    root = tree.getroot()
    fix_sequence_order(root)
    fix_linking(root)
    fix_scale(root, CLIPS)
    fix_speed(root, CLIPS)
    fix_transitions(root, TRANSITIONS, CLIPS)

    tree.write(OUTPUT_XML, xml_declaration=True, encoding="UTF-8")
    print(f"Post-processed {OUTPUT_XML}")
    print(f"Sequence: {SEQUENCE_WIDTH}x{SEQUENCE_HEIGHT} @ {SEQUENCE_RATE}fps")
    for c in CLIPS:
        speed = c.get("speed", 100)
        speed_str = f" @ {speed}%" if speed != 100 else ""
        print(f"  {c['label']}: {c['source']} ({c['in_s']}-{c['out_s']}s){speed_str}")


if __name__ == "__main__":
    main()
