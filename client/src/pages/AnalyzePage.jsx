import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Image as ImageIcon,
  Video as VideoIcon,
  Mic as AudioIcon,
  Sparkles,
  CheckCircle2,
  Play,
} from "lucide-react";

import Card from "../components/common/Card";
import Button from "../components/common/Button";
import FileUploader from "../components/analysis/FileUploader";
import MediaPreview from "../components/analysis/MediaPreview";
import LoadingSpinner from "../components/common/LoadingSpinner";
import ErrorMessage from "../components/common/ErrorMessage";
import { useToast } from "../context/ToastContext";
import { uploadMediaFile, analyzeMediaFile } from "../services/api";

export default function AnalyzePage() {
  const navigate = useNavigate();
  const { notify } = useToast();
  const [activeTab, setActiveTab] = useState("image");
  const [selectedFile, setSelectedFile] = useState(null);

  const [uploadStatus, setUploadStatus] = useState("idle");
  const [processingStep, setProcessingStep] = useState("upload");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadData, setUploadData] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);

  const handleTabChange = (type) => {
    setActiveTab(type);
    setSelectedFile(null);
    setUploadStatus("idle");
    setUploadProgress(0);
    setUploadData(null);
    setErrorMsg(null);
  };

  const handleFileSelect = (file) => {
    setSelectedFile(file);
    setUploadStatus("idle");
    setUploadProgress(0);
    setUploadData(null);
    setErrorMsg(null);
  };

  const handleRemoveFile = () => {
    setSelectedFile(null);
    setUploadStatus("idle");
    setUploadProgress(0);
    setUploadData(null);
    setErrorMsg(null);
  };

  const handleUploadFile = async () => {
    if (!selectedFile) return;

    setProcessingStep("upload");
    setUploadStatus("uploading");
    setUploadProgress(0);
    setErrorMsg(null);

    try {
      const response = await uploadMediaFile(selectedFile, (percent) => {
        setUploadProgress(percent);
      });

      setUploadStatus("completed");
      setUploadData(response);
      notify("File uploaded and ready for analysis.", "success");
    } catch (err) {
      setUploadStatus("failed");
      setErrorMsg(
        err.message ||
          "Upload failed. Please check file format and server status.",
      );
    }
  };

  const handleStartAnalysis = async () => {
    if (!uploadData) return;

    try {
      setUploadStatus("uploading");
      setProcessingStep("analysis");
      setUploadProgress(0);
      const result = await analyzeMediaFile(uploadData.mediaId, () => {});
      navigate(
        `/analysis/${result.analysisId || result.id || uploadData.mediaId}`,
        {
          state: result,
        },
      );
    } catch (err) {
      setUploadStatus("failed");
      setErrorMsg(err.message || "Analysis failed. Please try again.");
      notify(err.message || "Analysis could not be completed.", "error");
    }
  };

  return (
    <div className="space-y-8 animate-fade-in max-w-4xl mx-auto">
      <div className="text-center space-y-3">
        <div className="inline-flex items-center space-x-2 px-3.5 py-1.5 rounded-full bg-cyan-950/80 border border-cyan-500/30 text-cyan-300 text-xs font-semibold">
          <Sparkles className="w-4 h-4 text-cyan-400" />
          <span>Image, video and audio analysis</span>
        </div>

        <h1 className="text-3xl sm:text-4xl font-extrabold text-white font-['Outfit'] tracking-tight">
          Analyze media
        </h1>
        <p className="text-slate-400 text-xs sm:text-sm max-w-xl mx-auto">
          Upload a media file to review the model result, evidence, and quality information.
          RealLens AI supports Image, Video, and Audio detection.
        </p>
      </div>

      <div className="flex items-center justify-center p-1.5 rounded-2xl bg-slate-900 border border-slate-800 max-w-md mx-auto">
        <button
          type="button"
          onClick={() => handleTabChange("image")}
          aria-pressed={activeTab === "image"}
          className={`flex-1 flex items-center justify-center space-x-2 py-2.5 rounded-xl text-xs font-bold transition-all ${
            activeTab === "image"
              ? "bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20"
              : "text-slate-400 hover:text-white"
          }`}
        >
          <ImageIcon className="w-4 h-4" />
          <span>Image</span>
        </button>

        <button
          type="button"
          onClick={() => handleTabChange("video")}
          aria-pressed={activeTab === "video"}
          className={`flex-1 flex items-center justify-center space-x-2 py-2.5 rounded-xl text-xs font-bold transition-all ${
            activeTab === "video"
              ? "bg-indigo-500 text-white shadow-md shadow-indigo-500/20"
              : "text-slate-400 hover:text-white"
          }`}
        >
          <VideoIcon className="w-4 h-4" />
          <span>Video</span>
        </button>

        <button
          type="button"
          onClick={() => handleTabChange("audio")}
          aria-pressed={activeTab === "audio"}
          className={`flex-1 flex items-center justify-center space-x-2 py-2.5 rounded-xl text-xs font-bold transition-all ${
            activeTab === "audio"
              ? "bg-purple-500 text-white shadow-md shadow-purple-500/20"
              : "text-slate-400 hover:text-white"
          }`}
        >
          <AudioIcon className="w-4 h-4" />
          <span>Audio</span>
        </button>
      </div>

      {uploadStatus === "failed" && errorMsg && (
        <ErrorMessage
          title={processingStep === "analysis" ? "Analysis failed" : "Upload failed"}
          message={errorMsg}
          onRetry={handleUploadFile}
          dismissable
          onDismiss={() => setErrorMsg(null)}
        />
      )}

      {!selectedFile ? (
        <div className="space-y-4">
          <FileUploader
            onFileSelect={handleFileSelect}
            activeType={activeTab}
            disabled={uploadStatus === "uploading"}
          />
        </div>
      ) : (
        <div className="space-y-6">
          <MediaPreview
            file={selectedFile}
            mediaType={activeTab}
            onRemove={handleRemoveFile}
            onAnalyze={handleUploadFile}
            isAnalyzing={uploadStatus === "uploading"}
          />

          {uploadStatus === "uploading" && (
            <Card hoverable={false} className="border-cyan-500/40 py-8">
              <div className="space-y-4 text-center">
                {processingStep === "analysis" ? (
                  <LoadingSpinner
                    label="Analyzing your media…"
                    sublabel="The detection models are reviewing available evidence."
                  />
                ) : (
                  <>
                    <LoadingSpinner
                      label={`Uploading your file (${uploadProgress}%)`}
                      sublabel="Keep this page open while the upload completes."
                    />
                    <div
                      className="mx-auto h-2 w-full max-w-md overflow-hidden rounded-full bg-slate-200"
                      role="progressbar"
                      aria-label="File upload progress"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={uploadProgress}
                    >
                      <div
                        style={{ width: `${uploadProgress}%` }}
                        className="h-full bg-blue-700 transition-[width] duration-200"
                      />
                    </div>
                  </>
                )}
              </div>
            </Card>
          )}

          {uploadStatus === "completed" && uploadData && (
            <Card
              hoverable={false}
              className="border-emerald-500/40 bg-emerald-950/20"
            >
              <div className="space-y-4">
                <div className="flex items-center space-x-3 text-emerald-400">
                  <CheckCircle2 className="w-6 h-6 shrink-0" />
                  <div>
                    <h3 className="font-bold text-base text-white font-['Outfit']">
                      Upload completed
                    </h3>
                    <p className="text-xs text-emerald-300/80">
                      File verified, sanitized, and registered in media
                      database.
                    </p>
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-slate-950/90 font-mono text-xs text-slate-300 space-y-2 border border-slate-800">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Media ID:</span>
                    <span className="text-cyan-400 font-bold">
                      {uploadData.mediaId}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Unique Filename:</span>
                    <span className="text-slate-200 truncate max-w-[240px]">
                      {uploadData.filename}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Modality:</span>
                    <span className="text-indigo-400 uppercase font-bold">
                      {uploadData.mediaType}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">MIME Type:</span>
                    <span>{uploadData.mimeType}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">File Size:</span>
                    <span>
                      {(uploadData.size / (1024 * 1024)).toFixed(2)} MB (
                      {uploadData.size} bytes)
                    </span>
                  </div>
                </div>

                <div className="pt-2 flex justify-end">
                  <Button
                    variant="primary"
                    size="lg"
                    icon={Play}
                    onClick={handleStartAnalysis}
                    className="w-full sm:w-auto font-bold py-3.5"
                  >
                    Start Analysis
                  </Button>
                </div>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
