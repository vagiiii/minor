import importlib
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT.parent))
backend_package = importlib.import_module(REPO_ROOT.name)
forensic = importlib.import_module(REPO_ROOT.name + ".forensic")
metadata_module = importlib.import_module(REPO_ROOT.name + ".metadata_extractors")
extract_metadata = metadata_module.extract_metadata
parse_iso6709 = metadata_module._parse_iso6709

from PIL import Image
from docx import Document
from pypdf import PdfWriter

def _make_image(path: Path):
    Image.new("RGB", (32, 24), "red").save(path, format="JPEG")


def test_image_metadata_adapter_emits_dimensions_and_observation(tmp_path):
    path = tmp_path / "sample.jpg"
    _make_image(path)
    result = extract_metadata(str(path), path.name)
    assert result["supported"] is True
    keys = [row[4].get("key") for row in result["artifacts"] if row[0] == "file_metadata"]
    assert "Image width" in keys
    assert "Image height" in keys
    assert any(row[0] == "metadata_observation" for row in result["artifacts"])


def test_docx_metadata_adapter_extracts_core_properties(tmp_path):
    path = tmp_path / "sample.docx"
    document = Document()
    document.core_properties.author = "Synthetic Analyst"
    document.core_properties.title = "Training evidence"
    document.add_paragraph("Synthetic training content.")
    document.save(path)
    result = extract_metadata(str(path), path.name)
    assert result["supported"] is True
    values = [row[1] for row in result["artifacts"]]
    assert "Synthetic Analyst" in values
    assert "Training evidence" in values


def test_pdf_metadata_adapter_extracts_author_and_page_count(tmp_path):
    path = tmp_path / "sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_metadata({"/Author": "Synthetic Analyst", "/Title": "Training PDF"})
    with path.open("wb") as stream:
        writer.write(stream)
    result = extract_metadata(str(path), path.name)
    assert result["supported"] is True
    values = [row[1] for row in result["artifacts"]]
    assert "Synthetic Analyst" in values
    assert "1" in values


def test_process_file_includes_format_specific_metadata(tmp_path):
    path = tmp_path / "sample.jpg"
    _make_image(path)
    ident = forensic.identify(path.read_bytes()[:4096], path.name)
    ident["filename"] = path.name
    result = forensic.process_file(path, ident, forensic.PROFILES["full"],
                                   forensic.parse_tz("UTC"), 2026, 50 * 1024 * 1024)
    assert result["supported"] is True
    assert any(row[0] == "file_metadata" and row[4].get("key") == "Image width"
               for row in result["artifacts"])


def test_mp4_signature_is_identified_by_container_header():
    header = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 64
    identified = forensic.identify(header, "clip.mp4")
    assert identified["mime"] == "video/mp4"
    assert identified["label"] == "QuickTime/MP4 video"


def test_unknown_binary_metadata_remains_unsupported(tmp_path):
    path = tmp_path / "unknown.bin"
    path.write_bytes(b"\x00\x01\x02\x03" * 20)
    result = extract_metadata(str(path), path.name)
    assert result["supported"] is False



def test_quicktime_iso6709_location_is_parsed_and_bounded():
    assert parse_iso6709("+37.3317-122.0307+000.000/") == (37.3317, -122.0307)
    assert parse_iso6709("+91.0000+181.0000/") is None
    assert parse_iso6709("no location tag") is None


def test_metadata_triage_is_cautious_about_missing_exif(tmp_path):
    path = tmp_path / "screenshot.jpg"
    _make_image(path)
    ident = forensic.identify(path.read_bytes()[:4096], path.name)
    ident["filename"] = path.name
    result = forensic.process_file(path, ident, forensic.PROFILES["full"],
                                   forensic.parse_tz("UTC"), 2026, 50 * 1024 * 1024)
    indicators = [row for row in result["artifacts"] if row[0] == "forensic_indicator"]
    assert any(row[4]["indicator_id"] == "IMAGE_EXIF_ABSENT" for row in indicators)
    assert all("does not indicate deliberate sanitisation" in row[4]["caveat"]
               for row in indicators if row[4]["indicator_id"] == "IMAGE_EXIF_ABSENT")
    assessment = next(row for row in result["artifacts"] if row[0] == "metadata_risk_assessment")
    assert assessment[4]["requires_human_review"] is True
    assert assessment[4]["score"] <= 20


def test_pdf_metadata_triage_reports_missing_authoring_fields_without_claiming_tampering(tmp_path):
    path = tmp_path / "minimal.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    # Explicitly blank the fields that many PDF writers populate by default.
    writer.add_metadata({"/Author": "", "/Creator": "", "/Producer": ""})
    with path.open("wb") as stream:
        writer.write(stream)
    result = extract_metadata(str(path), path.name)
    from_package = importlib.import_module(REPO_ROOT.name + ".metadata_analysis")
    triage = from_package.analyse_metadata(result["artifacts"], path.name, "application/pdf")
    ids = [row[4]["indicator_id"] for row in triage if row[0] == "forensic_indicator"]
    assert "PDF_AUTHORING_FIELDS_ABSENT" in ids
    assert any("not proof" in row[4]["caveat"].lower() or "common" in row[4]["caveat"].lower()
               for row in triage if row[0] == "forensic_indicator")


def test_metadata_triage_flags_inconsistent_document_timestamps():
    from_package = importlib.import_module(REPO_ROOT.name + ".metadata_analysis")
    artifacts = [
        ("file_metadata", "2026-05-02T10:00:00", None, None, {"key": "Creation Date"}),
        ("file_metadata", "2026-05-01T10:00:00", None, None, {"key": "Modified Date"}),
    ]
    triage = from_package.analyse_metadata(artifacts, "training.pdf", "application/pdf")
    assert any(row[4]["indicator_id"] == "TIMESTAMP_ORDER_INCONSISTENT"
               for row in triage if row[0] == "forensic_indicator")


def test_metasleuth_signature_check_uses_binary_magic_bytes(tmp_path):
    from importlib import import_module
    metasleuth = import_module(REPO_ROOT.name + ".metasleuth_analysis")
    image = tmp_path / "renamed.jpg"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"synthetic-png-data")
    findings = metasleuth.analyse_file(str(image), image.name, [], "image/png")
    assert any(
        row[0] == "forensic_indicator"
        and row[4].get("indicator_id") == "FILE_SIGNATURE_EXTENSION_MISMATCH"
        and row[4].get("detected_format") == "PNG"
        for row in findings
    )
    assert any(row[0] == "metasleuth_assessment" for row in findings)


def test_metasleuth_does_not_flag_matching_jpeg_signature(tmp_path):
    from importlib import import_module
    metasleuth = import_module(REPO_ROOT.name + ".metasleuth_analysis")
    image = tmp_path / "valid.jpg"
    image.write_bytes(b"\xff\xd8\xff" + b"synthetic-jpeg-data")
    findings = metasleuth.analyse_file(str(image), image.name, [], "image/jpeg")
    assert not any(
        row[0] == "forensic_indicator"
        and row[4].get("indicator_id") == "FILE_SIGNATURE_EXTENSION_MISMATCH"
        for row in findings
    )


def test_metadata_parser_rejects_oversized_evidence_before_dispatch(tmp_path, monkeypatch):
    path = tmp_path / "oversized.jpg"
    path.write_bytes(b"synthetic-image-payload")
    called = False

    def parser_must_not_run(_path):
        nonlocal called
        called = True
        raise AssertionError("oversized evidence reached an image parser")

    monkeypatch.setattr(metadata_module, "_image", parser_must_not_run)
    result = extract_metadata(str(path), path.name, max_bytes=8, detected_mime="image/jpeg")

    assert result["supported"] is False
    assert called is False
    assert any("exceeds the configured parser budget" in item for item in result["limitations"])
    assert any(row[4].get("key") == "Evidence size (bytes)" for row in result["artifacts"])


def test_docx_metadata_rejects_high_compression_ratio_archive(tmp_path):
    path = tmp_path / "archive-bomb.docx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "A" * (1024 * 1024))
        archive.writestr("docProps/core.xml", "<coreProperties/>")

    artifacts, limitations, supported = metadata_module._docx(str(path))

    assert supported is False
    assert artifacts == []
    assert any("compression-ratio limit" in item for item in limitations)


def test_iso6709_parser_rejects_valid_prefix_with_trailing_garbage():
    assert parse_iso6709("+37.3317-122.0307/attacker-suffix") is None
    assert parse_iso6709("prefix+37.3317-122.0307/") is None
    assert parse_iso6709("+90.0000-180.0000/") == (90.0, -180.0)


def test_image_exif_gps_rejects_out_of_range_coordinates(tmp_path, monkeypatch):
    path = tmp_path / "invalid-gps.jpg"
    _make_image(path)

    class FakeExif(dict):
        def get_ifd(self, _tag):
            return {
                2: (91.0, 0.0, 0.0),
                4: (181.0, 0.0, 0.0),
                1: "N",
                3: "E",
            }

    class FakeImage:
        format = "JPEG"
        width = 32
        height = 24
        mode = "RGB"
        n_frames = 1

        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def getexif(self): return FakeExif({34853: 1})

    class FakePILImage:
        @staticmethod
        def open(_path): return FakeImage()

    import PIL
    monkeypatch.setattr(PIL, "Image", FakePILImage, raising=False)
    artifacts, limitations, supported = metadata_module._image(str(path))
    assert supported is True
    assert not any(row[0] == "gps_coordinate" for row in artifacts)
    assert any("invalid or incomplete" in item for item in limitations)


def test_image_metadata_rejects_excessive_pixel_dimensions(tmp_path, monkeypatch):
    path = tmp_path / "huge.jpg"
    path.write_bytes(b"synthetic")

    class FakeImage:
        format = "JPEG"
        width = 200_000
        height = 200_000
        mode = "RGB"
        n_frames = 1

        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def getexif(self): raise AssertionError("EXIF must not be read for oversized image")

    class FakePILImage:
        @staticmethod
        def open(_path): return FakeImage()

    import PIL
    monkeypatch.setattr(PIL, "Image", FakePILImage, raising=False)
    artifacts, limitations, supported = metadata_module._image(str(path))
    assert artifacts == []
    assert supported is False
    assert any("pixel metadata safety limit" in item for item in limitations)


def test_image_metadata_rejects_excessive_animation_frames(tmp_path, monkeypatch):
    path = tmp_path / "many-frames.gif"
    path.write_bytes(b"synthetic")

    class FakeImage:
        format = "GIF"
        width = 10
        height = 10
        mode = "RGB"
        n_frames = metadata_module.MAX_IMAGE_FRAMES + 1

        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def getexif(self): raise AssertionError("EXIF must not be read for excessive frame count")

    class FakePILImage:
        @staticmethod
        def open(_path): return FakeImage()

    import PIL
    monkeypatch.setattr(PIL, "Image", FakePILImage, raising=False)
    artifacts, limitations, supported = metadata_module._image(str(path))
    assert artifacts == []
    assert supported is False
    assert any("frame metadata safety limit" in item for item in limitations)


def test_pdf_metadata_rejects_excessive_page_count(tmp_path, monkeypatch):
    path = tmp_path / "many-pages.pdf"
    path.write_bytes(b"%PDF-synthetic")

    class FakeReader:
        is_encrypted = False
        metadata = {}

        def __init__(self, *_args, **_kwargs): pass

        @property
        def pages(self):
            return [None] * (metadata_module.MAX_PDF_PAGES + 1)

    import pypdf
    monkeypatch.setattr(pypdf, "PdfReader", FakeReader)
    artifacts, limitations, supported = metadata_module._pdf(str(path))
    assert supported is False
    assert any("page metadata safety limit" in item for item in limitations)



def test_docx_metadata_rejects_duplicate_archive_member_names(tmp_path):
    path = tmp_path / "duplicate-members.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
        archive.writestr("docProps/core.xml", "<coreProperties/>")
        archive.writestr("word/document.xml", "<document>second</document>")

    artifacts, limitations, supported = metadata_module._docx(str(path))
    assert supported is False
    assert artifacts == []
    assert any("duplicate member names" in item for item in limitations)


def test_local_whisper_transcription_emits_timestamped_segments_without_network(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.wav"
    path.write_bytes(b"synthetic audio fixture")
    model = tmp_path / "ggml-tiny.bin"
    model.write_bytes(b"synthetic model placeholder")
    monkeypatch.setenv("TRACEDF_WHISPER_MODEL", str(model))
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/whisper-cli")
    calls = []

    class Completed:
        returncode = 0

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        output_base = command[command.index("-of") + 1]
        Path(output_base + ".vtt").write_text(
            "WEBVTT\n\n00:00:01.000 --> 00:00:02.500\n"
            "synthetic spoken evidence\n",
            encoding="utf-8",
        )
        return Completed()

    monkeypatch.setattr(metadata_module.subprocess, "run", fake_run)
    artifacts, limitations = metadata_module._audio_transcription(str(path))
    segments = [item for item in artifacts if item[0] == "transcript_segment"]
    assert len(segments) == 1
    assert segments[0][1] == "synthetic spoken evidence"
    assert segments[0][3] == "00:00:01.000"
    assert segments[0][4]["end"] == "00:00:02.500"
    assert calls[0][1]["shell"] is False
    assert calls[0][1]["timeout"] == 180
    assert not limitations


def test_local_whisper_transcription_reports_missing_model_without_external_fallback(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.wav"
    path.write_bytes(b"synthetic audio fixture")
    monkeypatch.delenv("TRACEDF_WHISPER_MODEL", raising=False)
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/whisper-cli")
    artifacts, limitations = metadata_module._audio_transcription(str(path))
    assert artifacts == []
    assert any("No evidence was sent to an external service" in item for item in limitations)


def test_ffprobe_audio_adapter_extracts_bounded_container_and_stream_metadata(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.wav"
    path.write_bytes(b"synthetic audio")
    calls = []

    class Completed:
        returncode = 0
        stdout = (
            b'{"format":{"format_name":"wav","duration":"2.5","size":"1000"},'
            b'"streams":[{"codec_type":"audio","codec_name":"pcm_s16le",'
            b'"sample_rate":"44100","channels":2}]}'
        )

    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return Completed()

    monkeypatch.setattr(metadata_module.subprocess, "run", fake_run)
    artifacts, limitations, supported = metadata_module._audio(str(path))
    assert supported is True
    assert any(row[4].get("key") == "Audio container: format_name" and row[1] == "wav"
               for row in artifacts)
    assert any(row[4].get("key") == "Audio stream 1: sample_rate" and row[1] == "44100"
               for row in artifacts)
    assert calls[0][1]["timeout"] == 15
    assert calls[0][1]["shell"] is False
    assert calls[0][1]["stdin"] is metadata_module.subprocess.DEVNULL
    assert not limitations


def test_ffprobe_audio_adapter_fails_closed_on_timeout(tmp_path, monkeypatch):
    path = tmp_path / "slow.wav"
    path.write_bytes(b"synthetic audio")
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")

    def timeout(*_args, **_kwargs):
        raise metadata_module.subprocess.TimeoutExpired("ffprobe", 15)

    monkeypatch.setattr(metadata_module.subprocess, "run", timeout)
    artifacts, limitations, supported = metadata_module._audio(str(path))
    assert supported is False
    assert artifacts == []
    assert any("15-second" in item for item in limitations)


def test_audio_metadata_adapter_fails_closed_for_malformed_container(tmp_path):
    path = tmp_path / "malformed.mp3"
    path.write_bytes(b"not-an-audio-container" * 32)
    artifacts, limitations, supported = metadata_module._audio(str(path))
    assert supported is False
    assert not artifacts
    assert limitations


def test_ffprobe_video_adapter_uses_bounded_timeout_and_shell_free_arguments(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.mp4"
    path.write_bytes(b"synthetic video")
    calls = []

    class Completed:
        returncode = 0
        stdout = b'{"format":{"format_name":"mov,mp4","duration":"1.0"},"streams":[{"codec_type":"video","codec_name":"h264"}]}'
        stderr = b""

    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return Completed()

    monkeypatch.setattr(metadata_module.subprocess, "run", fake_run)
    artifacts, limitations, supported = metadata_module._video(str(path))
    assert supported is True
    assert any(row[4].get("key") == "Video container: format_name" for row in artifacts)
    assert calls[0][1]["timeout"] == 25
    assert calls[0][1]["shell"] is False
    assert calls[0][1]["stdin"] is metadata_module.subprocess.DEVNULL


def test_ffprobe_video_adapter_rejects_oversized_metadata_response(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.mp4"
    path.write_bytes(b"synthetic video")

    class Completed:
        returncode = 0
        stdout = b" " * (2 * 1024 * 1024 + 1)
        stderr = b""

    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")
    monkeypatch.setattr(metadata_module.subprocess, "run", lambda *_args, **_kwargs: Completed())
    artifacts, limitations, supported = metadata_module._video(str(path))
    assert supported is False
    assert artifacts == []
    assert any("2 MiB safety limit" in item for item in limitations)


def test_ffprobe_video_adapter_fails_closed_on_timeout(tmp_path, monkeypatch):
    path = tmp_path / "slow.mp4"
    path.write_bytes(b"synthetic video")
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")

    def timeout(*_args, **_kwargs):
        raise metadata_module.subprocess.TimeoutExpired("ffprobe", 25)

    monkeypatch.setattr(metadata_module.subprocess, "run", timeout)
    artifacts, limitations, supported = metadata_module._video(str(path))
    assert supported is False
    assert artifacts == []
    assert any("25-second" in item for item in limitations)


def test_ffprobe_video_adapter_reports_missing_tool_without_invoking_subprocess(tmp_path, monkeypatch):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"synthetic video")
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: None)
    called = False

    def forbidden(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("subprocess must not run when ffprobe is absent")

    monkeypatch.setattr(metadata_module.subprocess, "run", forbidden)
    monkeypatch.setattr(metadata_module, "_video_mutagen", lambda _path: ([], ["fallback unavailable"], False))
    artifacts, limitations, supported = metadata_module._video(str(path))
    assert supported is False
    assert artifacts == []
    assert called is False
    assert any("install FFprobe" in item for item in limitations)


def test_ffprobe_video_adapter_limits_probe_and_selected_metadata_fields(tmp_path, monkeypatch):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"synthetic video")
    calls = []

    class Completed:
        returncode = 0
        stdout = b'{"format":{"format_name":"mov,mp4"},"streams":[{"codec_type":"video","codec_name":"h264","width":640,"height":480}]}'
        stderr = b""

    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return Completed()

    monkeypatch.setattr(metadata_module.subprocess, "run", fake_run)
    artifacts, limitations, supported = metadata_module._video(str(path))
    assert supported is True
    command = calls[0][0]
    assert "-probesize" in command and "10M" in command
    assert "-analyzeduration" in command and "10M" in command
    assert "-max_alloc" in command and "64M" in command
    assert "-show_entries" in command
    assert "-max_streams" in command and "32" in command
    assert calls[0][1]["timeout"] == 25
    assert calls[0][1]["shell"] is False


def test_video_adapter_does_not_invoke_unbounded_in_process_mediainfo(tmp_path, monkeypatch):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"synthetic video")
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        metadata_module,
        "_video_mutagen",
        lambda _path: ([], ["MP4 fallback unavailable"], False),
    )
    import pymediainfo
    called = False

    def forbidden_parse(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("in-process MediaInfo must not parse untrusted media")

    monkeypatch.setattr(pymediainfo.MediaInfo, "parse", forbidden_parse)
    artifacts, limitations, supported = metadata_module._video(str(path))
    assert supported is False
    assert artifacts == []
    assert called is False
    assert any("disabled for untrusted evidence" in item for item in limitations)


def test_exif_and_gps_tag_enumeration_is_bounded(tmp_path, monkeypatch):
    path = tmp_path / "many-tags.jpg"
    _make_image(path)

    class FakeExif(dict):
        def get_ifd(self, _tag):
            return {i: "x" for i in range(5000)}

    class FakeImage:
        format = "JPEG"
        width = 32
        height = 24
        mode = "RGB"
        n_frames = 1

        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def getexif(self): return FakeExif({i: "x" for i in range(5000)})

    class FakePILImage:
        @staticmethod
        def open(_path): return FakeImage()

    import PIL
    monkeypatch.setattr(PIL, "Image", FakePILImage, raising=False)
    artifacts, limitations, supported = metadata_module._image(str(path))
    assert supported is True
    assert len(artifacts) <= metadata_module.MAX_METADATA_ITEMS + 10


def test_audio_metadata_uses_bounded_shell_free_ffprobe(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.wav"
    path.write_bytes(b"synthetic audio")
    calls = []

    class Completed:
        returncode = 0
        stdout = b'{"format":{"format_name":"wav","duration":"1.0"},"streams":[{"codec_type":"audio","codec_name":"pcm_s16le","sample_rate":"48000","channels":2}]}'
        stderr = b""

    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return Completed()

    monkeypatch.setattr(metadata_module.subprocess, "run", fake_run)
    artifacts, limitations, supported = metadata_module._audio(str(path))
    assert supported is True
    assert any(row[4].get("key") == "Audio stream 1: codec_name" for row in artifacts)
    assert calls[0][1]["timeout"] == 15
    assert calls[0][1]["shell"] is False
    assert calls[0][1]["stdin"] is metadata_module.subprocess.DEVNULL
    assert "-probesize" in calls[0][0]
    assert "-max_streams" in calls[0][0] and "32" in calls[0][0]
    assert calls[0][1]["stderr"] is metadata_module.subprocess.DEVNULL


def test_audio_metadata_fails_closed_on_ffprobe_timeout(tmp_path, monkeypatch):
    path = tmp_path / "slow.wav"
    path.write_bytes(b"synthetic audio")
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/ffprobe")
    monkeypatch.setattr(
        metadata_module.subprocess, "run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            metadata_module.subprocess.TimeoutExpired("ffprobe", 15)
        ),
    )
    artifacts, limitations, supported = metadata_module._audio(str(path))
    assert supported is False
    assert artifacts == []
    assert any("15-second" in item for item in limitations)


def test_audio_metadata_does_not_fall_back_to_unbounded_mutagen(tmp_path, monkeypatch):
    path = tmp_path / "clip.mp3"
    path.write_bytes(b"synthetic audio")
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: None)
    import mutagen
    called = False

    def forbidden(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("unbounded Mutagen audio parsing must not be invoked")

    monkeypatch.setattr(mutagen, "File", forbidden)
    artifacts, limitations, supported = metadata_module._audio(str(path))
    assert supported is False
    assert artifacts == []
    assert called is False
    assert any("FFprobe" in item for item in limitations)


def test_pdf_adapter_extracts_page_text_with_page_provenance(tmp_path):
    path = tmp_path / "content.pdf"
    from reportlab.pdfgen import canvas
    output = canvas.Canvas(str(path), pagesize=(300, 300))
    output.drawString(20, 200, "Contact analyst@example.org")
    output.save()
    result = extract_metadata(str(path), path.name)
    extracted = [row for row in result["artifacts"] if row[0] == "extracted_text"]
    assert extracted
    assert extracted[0][4]["page"] == 1
    assert "analyst@example.org" in extracted[0][1]

def test_docx_adapter_extracts_paragraphs_and_table_text(tmp_path):
    path = tmp_path / "content.docx"
    document = Document()
    document.add_paragraph("Contact analyst@example.org for review.")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Reference 192.0.2.10"
    document.save(path)
    result = extract_metadata(str(path), path.name)
    extracted = [row for row in result["artifacts"] if row[0] == "extracted_text"]
    assert any("analyst@example.org" in row[1] for row in extracted)
    assert any("192.0.2.10" in row[1] for row in extracted)
    assert any(row[4].get("table") == 1 for row in extracted)


def test_process_file_extracts_indicators_from_embedded_document_text(tmp_path):
    path = tmp_path / "case.docx"
    document = Document()
    document.add_paragraph("Observed endpoint 192.0.2.44 and contact analyst@example.org")
    document.save(path)
    ident = forensic.identify(path.read_bytes()[:4096], path.name)
    ident["filename"] = path.name
    result = forensic.process_file(path, ident, forensic.PROFILES["full"],
                                   forensic.parse_tz("UTC"), 2026, 50 * 1024 * 1024)
    indicators = [row for row in result["artifacts"] if row[0] == "indicator"]
    values = {row[1] for row in indicators}
    assert "192.0.2.44" in values
    assert "analyst@example.org" in values
    assert all(row[4].get("extraction_source") == "embedded_document_text"
               for row in indicators)


def test_image_intelligence_emits_non_cryptographic_perceptual_fingerprint(tmp_path):
    path = tmp_path / "triage.jpg"
    _make_image(path)
    artifacts, limitations = metadata_module._image_intelligence(str(path))
    fingerprints = [row for row in artifacts if row[0] == "image_fingerprint"]
    assert fingerprints
    assert len(fingerprints[0][1]) == 16
    assert fingerprints[0][4]["algorithm"] == "dHash-8x8"
    assert fingerprints[0][4]["not_a_cryptographic_hash"] is True


def test_audio_transcription_reports_missing_local_engine_without_external_fallback(tmp_path, monkeypatch):
    path = tmp_path / "recording.wav"
    path.write_bytes(b"RIFF\\x00\\x00\\x00\\x00WAVE")
    monkeypatch.delenv("TRACEDF_WHISPER_MODEL", raising=False)
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: None)
    artifacts, limitations = metadata_module._audio_transcription(str(path))
    assert artifacts == []
    assert limitations
    assert "not run" in limitations[0].lower()
    assert "No evidence was sent to an external service" in limitations[0]


def test_image_ocr_extracts_bounded_source_reviewable_text(tmp_path, monkeypatch):
    path = tmp_path / "screenshot.png"
    _make_image(path)
    monkeypatch.setattr(metadata_module.shutil, "which", lambda _name: "/usr/bin/tesseract")

    def fake_run(command, **kwargs):
        assert command[2] == "stdout"
        assert kwargs["timeout"] == 20
        assert kwargs["shell"] is False
        assert kwargs["stdin"] is metadata_module.subprocess.DEVNULL
        return type("Completed", (), {
            "returncode": 0,
            "stdout": b"Case reference TRACE-2026-01\\nObserved IP 192.0.2.55\\n",
        })()

    monkeypatch.setattr(metadata_module.subprocess, "run", fake_run)
    result = metadata_module.extract_metadata(str(path), path.name)
    ocr_rows = [row for row in result["artifacts"] if row[0] == "extracted_text"]
    assert len(ocr_rows) == 1
    assert "TRACE-2026-01" in ocr_rows[0][1]
    assert ocr_rows[0][4]["extraction_method"] == "tesseract_ocr"
    assert ocr_rows[0][4]["requires_human_review"] is True
