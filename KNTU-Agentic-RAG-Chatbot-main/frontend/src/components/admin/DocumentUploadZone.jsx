import { useState, useRef } from "react";
import {
  CloudArrowUpIcon,
  DocumentTextIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import * as documentService from "../../services/documentService";
import { useToast } from "../../context/ToastContext";
import Spinner from "../ui/Spinner";

const ALLOWED = ["md", "pdf", "txt", "docx"];

function formatBytes(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function fileKey(file) {
  return `${file.name}-${file.size}-${file.lastModified}`;
}

export default function DocumentUploadZone({ onUploaded }) {
  const toast = useToast();
  const [files, setFiles] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const inputRef = useRef(null);

  const pickFiles = (list) => {
    const incoming = Array.from(list || []);
    if (!incoming.length) return;

    const valid = [];
    let rejected = 0;
    for (const file of incoming) {
      const ext = file.name.split(".").pop().toLowerCase();
      if (!ALLOWED.includes(ext)) {
        rejected += 1;
        continue;
      }
      valid.push(file);
    }

    if (rejected) {
      toast.error(
        "برخی فایل‌ها فرمت مجاز نداشتند. فقط .md, .pdf, .txt, .docx پذیرفته می‌شود",
      );
    }
    if (!valid.length) return;

    setFiles((prev) => {
      const seen = new Set(prev.map(fileKey));
      const merged = [...prev];
      for (const file of valid) {
        const key = fileKey(file);
        if (!seen.has(key)) {
          seen.add(key);
          merged.push(file);
        }
      }
      return merged;
    });
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    pickFiles(e.dataTransfer.files);
  };

  const removeFile = (key) => {
    setFiles((prev) => prev.filter((file) => fileKey(file) !== key));
  };

  const clearFiles = () => setFiles([]);

  const handleUpload = async () => {
    if (!files.length) return;
    setUploading(true);
    try {
      const docs = await documentService.uploadDocuments(files);
      const indexed = docs.filter((doc) => doc.status === "indexed").length;
      const errored = docs.filter((doc) => doc.status === "error").length;
      if (errored) {
        toast.error(
          `${docs.length} سند بارگذاری شد؛ ${errored} سند در ایندکس موتور خطا داشت`,
        );
      } else if (indexed) {
        toast.success(
          `${docs.length} سند بارگذاری و ${indexed} سند Markdown ایندکس شد`,
        );
      } else {
        toast.success(`${docs.length} سند با موفقیت بارگذاری شد`);
      }
      setFiles([]);
      onUploaded?.(docs);
    } catch {
      toast.error("خطا در بارگذاری اسناد. دوباره تلاش کنید");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  return (
    <div className="space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
          dragging
            ? "border-kntu-navy dark:border-kntu-navyLight bg-kntu-navy/5 dark:bg-kntu-navyLight/10"
            : "border-kntu-gray-200 dark:border-night-border ui-hover-border ui-hover-surface"
        }`}
      >
        <CloudArrowUpIcon className="h-10 w-10 text-kntu-gray-600 dark:text-night-muted mx-auto mb-2" />
        <p className="text-kntu-gray-900 dark:text-night-text font-medium">
          فایل‌ها را اینجا رها کنید
        </p>
        <p className="text-kntu-gray-600 dark:text-night-muted text-sm mt-1">
          یا کلیک کنید و چند سند را همزمان انتخاب کنید
        </p>
        <p className="text-kntu-gray-600 dark:text-night-muted text-xs mt-2">
          فرمت‌های مجاز: PDF · Markdown · Word · TXT
        </p>
        <input
          ref={inputRef}
          type="file"
          accept=".md,.pdf,.txt,.docx"
          multiple
          className="hidden"
          onChange={(e) => pickFiles(e.target.files)}
        />
      </div>

      {files.length > 0 && (
        <div className="bg-kntu-gray-50 dark:bg-night-800 border border-kntu-gray-200 dark:border-night-border rounded-lg animate-fadeIn overflow-hidden">
          <div className="flex items-center justify-between gap-3 px-4 py-3 border-b border-kntu-gray-200 dark:border-night-border">
            <div>
              <p className="text-sm font-semibold text-kntu-gray-900 dark:text-night-text">
                {files.length} سند آماده بارگذاری
              </p>
              <p className="text-xs text-kntu-gray-600 dark:text-night-muted">
                فایل‌های Markdown پس از آپلود در موتور Kaggle ایندکس می‌شوند.
              </p>
            </div>
            <button
              onClick={clearFiles}
              disabled={uploading}
              className="text-xs text-kntu-gray-600 dark:text-night-muted hover:text-red-500 disabled:opacity-50"
            >
              پاک کردن انتخاب‌ها
            </button>
          </div>

          <div className="max-h-56 overflow-y-auto divide-y divide-kntu-gray-100 dark:divide-night-border">
            {files.map((file) => {
              const key = fileKey(file);
              return (
                <div key={key} className="flex items-center gap-3 px-4 py-3">
                  <DocumentTextIcon className="h-5 w-5 text-kntu-navy dark:text-kntu-navyLight flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-kntu-gray-900 dark:text-night-text truncate">
                      {file.name}
                    </p>
                    <p className="text-xs text-kntu-gray-600 dark:text-night-muted">
                      {formatBytes(file.size)}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeFile(key)}
                    disabled={uploading}
                    className="text-kntu-gray-600 dark:text-night-muted hover:text-red-500 transition-colors disabled:opacity-50"
                    title="حذف از صف بارگذاری"
                    aria-label={`حذف «${file.name}» از صف بارگذاری`}
                  >
                    <XMarkIcon className="h-5 w-5" aria-hidden="true" />
                  </button>
                </div>
              );
            })}
          </div>

          <div className="flex justify-end px-4 py-3 border-t border-kntu-gray-200 dark:border-night-border">
            <button
              onClick={handleUpload}
              disabled={uploading || !files.length}
              className="flex-shrink-0 flex items-center gap-2 bg-kntu-navy hover:bg-kntu-navyDark text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors disabled:opacity-50"
            >
              {uploading && <Spinner size="sm" />}
              بارگذاری و ایندکس {files.length} سند
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
