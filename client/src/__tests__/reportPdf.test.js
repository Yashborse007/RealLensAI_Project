import { describe, expect, it } from "vitest";
import {
  buildAnalysisReportContent,
  generateAnalysisReportPdf,
} from "../utils/reportPdf";

describe("buildAnalysisReportContent", () => {
  it("includes evidence, accessible summaries, and honest accuracy context", () => {
    const report = buildAnalysisReportContent({
      id: "analysis-123",
      fileName: "sample-video.mp4",
      mediaType: "video",
      predictionLabel: "FAKE",
      confidenceScore: 0.98,
      model: "AIDE",
      modelVersion: "v2",
      evidence: [
        {
          type: "Temporal anomaly",
          severity: "high",
          description: "Inconsistent motion was reported.",
          metricValue: "0.91 anomaly score",
          details: [
            {
              frame_number: 12,
              timestamp: 4.5,
              prediction: "FAKE",
              confidence: 0.91,
            },
          ],
        },
      ],
      sampleHeatmaps: [
        { frameIndex: 12, timecode: "00:04.5", note: "Motion inconsistency" },
      ],
    });

    expect(report.seoTitle).toContain("AI Deepfake Detection Report");
    expect(report.seoKeywords).toContain("media authenticity analysis");
    expect(report.technicalSummary).toContain("98% model confidence");
    expect(report.plainLanguageSummary).toContain("not proof of a deepfake");
    expect(report.accuracyDisclosure).toContain(
      "not an accuracy percentage",
    );
    expect(report.gradCamEvidence).toContain("12 @ 4.5s FAKE (91%)");
    expect(report.gradCamEvidence).toContain("0.91 anomaly score");
    expect(report.suspiciousFrames).toContain("Motion inconsistency");
  });

  it("reports supplied accuracy metrics as unverified dataset-level results", () => {
    const report = buildAnalysisReportContent({
      evaluationMetrics: { test_accuracy: 0.98 },
    });

    expect(report.accuracyDisclosure).toContain("model supplied an accuracy metric");
    expect(report.accuracyDisclosure).toContain(
      "not a guarantee for this individual file",
    );
  });

  it("builds an audio report with voice metadata and no visual claims", () => {
    const report = buildAnalysisReportContent({
      fileName: "voice.wav",
      mediaType: "audio",
      predictionLabel: "REAL",
      confidenceScore: 0.72,
      evidence: [
        {
          type: "audio_analysis",
          details: { model: "AudioSpectrogramClassifier", sample_rate: 22050 },
        },
      ],
      duration: 4.5,
    });

    expect(report.mediaType).toBe("AUDIO");
    expect(report.assetDescription).toBe("Uploaded audio recording");
    expect(report.sampleRate).toBe("22050 Hz");
    expect(report.gradCamEvidence).toContain("sample rate: 22050");
    expect(report.duration).toBe("4.5");
    expect(report.plainLanguageSummary).not.toContain("sensor");
  });

  it("identifies webcam reports as single-frame snapshots", () => {
    const report = buildAnalysisReportContent({
      fileName: "webcam-frame.jpg",
      mediaType: "webcam",
      predictionLabel: "UNCERTAIN",
      confidenceScore: 0,
    });

    expect(report.mediaType).toBe("WEBCAM");
    expect(report.assetDescription).toBe("Single live webcam frame");
    expect(report.summary).toContain("one analyzed frame");
  });

  it.each([
    ["audio", "voice-recording.wav", "voice-recording_forensic_report.pdf"],
    ["webcam", "webcam-frame.jpg", "webcam-frame_forensic_report.pdf"],
  ])("generates a downloadable PDF for %s", (mediaType, fileName, expectedName) => {
    const result = generateAnalysisReportPdf(
      {
        id: `${mediaType}-case-1`,
        fileName,
        mediaType,
        predictionLabel: "UNCERTAIN",
        confidenceScore: 0,
      },
      { autoDownload: false },
    );

    expect(result.fileName).toBe(expectedName);
    expect(result.blob.type).toBe("application/pdf");
    expect(result.base64).toContain("base64,");
  });
});
