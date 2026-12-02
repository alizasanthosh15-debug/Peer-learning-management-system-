/* =========================================================
   PeerLearn: browser-side check for the file upload form
   =========================================================
   Checks the chosen file's type and size BEFORE it is uploaded, so the user
   gets an instant message and a big file is never sent for nothing.
   Django checks everything again on the server, because this can be bypassed.
   ========================================================= */

const uploadForm = document.getElementById("upload-form");
const fileInput = document.getElementById("file-input");
const uploadErrors = document.getElementById("upload-errors");

// The limits come from Django (settings.py) through data-* attributes in files.html
const maxBytes = Number(uploadForm.dataset.maxBytes);
const allowed = uploadForm.dataset.allowed.split(",");       // ["pdf", "docx", ...]

function showError(message) {
  uploadErrors.textContent = message;          // textContent: plain text, never HTML
  uploadErrors.classList.remove("hidden");
}

function hideError() {
  uploadErrors.textContent = "";
  uploadErrors.classList.add("hidden");
}

// Returns an error message, or "" when the file is fine.
function checkFile(file) {
  if (!file) {
    return "Please choose a file to upload.";
  }
  const extension = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
  if (!allowed.includes(extension)) {
    return "This file type is not allowed. Please upload a PDF, DOCX, XLSX, CSV, JPG or PNG file.";
  }
  if (file.size === 0) {
    return "The file is empty.";
  }
  if (file.size > maxBytes) {
    return "The file is too large. The maximum size is " + Math.floor(maxBytes / (1024 * 1024)) + " MB.";
  }
  return "";
}

// Check as soon as a file is chosen...
fileInput.addEventListener("change", function () {
  const problem = fileInput.files.length ? checkFile(fileInput.files[0]) : "";
  if (problem) {
    showError(problem);
  } else {
    hideError();
  }
});

// ...and again when the form is submitted.
uploadForm.addEventListener("submit", function (event) {
  const problem = checkFile(fileInput.files[0]);
  if (problem) {
    event.preventDefault();                    // stop the upload
    showError(problem);
  }
});
