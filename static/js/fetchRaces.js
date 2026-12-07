async function fetchDay(dateText) {
  const status = document.getElementById("fetchStatus");
  const spinner = document.getElementById("fetchSpinner");

  if (!dateText) {
    status.textContent = "Invalid race date (input is empty)";
    status.style.color = "red";
    return;
  }

  status.textContent = "Fetching... (this can take a few seconds)";
  status.style.color = "";
  spinner.hidden = false;

  try {
    const res = await fetch(`/fetch/${encodeURIComponent(dateText)}`, {
      method: "POST",
    });
    const text = await res.text();
    let body = {};
    try {
      body = JSON.parse(text);
    } catch {
      /* response wasn't JSON */
    }

    if (!res.ok) {
      status.textContent = body.error || `Server error ${res.status}`;
      status.style.color = "red";
      return;
    }

    status.textContent = `Imported ${body.imported} race(s). Redirecting...`;
    window.location.href = `/view?date=${encodeURIComponent(dateText)}`;
  } 
  
  catch (err) {
    status.textContent = "Network error";
    status.style.color = "red";
  } 
  finally {
    spinner.hidden = true;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const btn = document.getElementById("fetchButton");
  const input = document.getElementById("fetchDate");
  if (!btn || !input) return;

  btn.addEventListener("click", async () => {
    btn.disabled = true;
    try {
      await fetchDay(input.value);
    } finally {
      btn.disabled = false;
    }
  });
});
