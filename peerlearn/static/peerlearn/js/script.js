/* =========================================================
   PeerLearn — Lab 2 JavaScript, now working WITH Django
   =========================================================
   Runs on the Book / Offer Session page only.

   What it does:
     1. Handles the form's submit event and the Reset button's click event
     2. Reads the values typed into the fields
     3. Validates them in the browser (fast feedback)
     4. Shows the list of problems by changing the page content

   What changed from Lab 2:
     - If everything is valid, the form is now SUBMITTED to Django, which
       validates again on the server and saves it to the database.
       (Before, there was no server, so we always called preventDefault()
       and faked a confirmation message.)
     - The success message now comes from Django's messages framework.
   ========================================================= */

const form = document.getElementById("session-form");
const errorBox = document.getElementById("form-errors");
const resetBtn = document.getElementById("reset-btn");

form.addEventListener("submit", function (event) {

  // Read the values the user entered (.trim() removes spaces at both ends)
  const name = document.getElementById("student-name").value.trim();
  const email = document.getElementById("email").value.trim();
  const skill = document.getElementById("skill").value.trim();
  const category = document.getElementById("category").value;
  const date = document.getElementById("session-date").value;
  const time = document.getElementById("session-time").value;

  // Collect every problem so the user sees all of them at once
  const errors = [];

  if (name === "") {
    errors.push("Please enter your full name.");
  }

  // Simple email check: must contain "@" and a "."
  if (email === "" || !email.includes("@") || !email.includes(".")) {
    errors.push("Please enter a valid email address.");
  }

  if (skill === "") {
    errors.push("Please enter the skill you want to book or offer.");
  }

  if (category === "") {
    errors.push("Please select a skill category.");
  }

  if (date === "") {
    errors.push("Please choose a preferred date.");
  } else {
    const chosenDate = new Date(date);
    const today = new Date();
    today.setHours(0, 0, 0, 0);   // compare dates only, ignore the time of day
    if (chosenDate < today) {
      errors.push("The session date can't be in the past.");
    }
  }

  if (time === "") {
    errors.push("Please choose a preferred time.");
  }

  if (errors.length > 0) {
    // Invalid: STOP the submission and show the errors.
    event.preventDefault();

    let errorHTML = "<strong>Please fix the following before submitting:</strong><ul>";
    errors.forEach(function (message) {
      errorHTML += "<li>" + message + "</li>";
    });
    errorHTML += "</ul>";

    errorBox.innerHTML = errorHTML;
    errorBox.classList.remove("hidden");
  }
  // Valid: we do nothing, so the browser sends the form to Django.
});

// Reset button: also hide any error message that is showing
resetBtn.addEventListener("click", function () {
  errorBox.classList.add("hidden");
  errorBox.innerHTML = "";
});
