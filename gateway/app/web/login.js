"use strict";
const $ = id => document.getElementById(id);
const pin = $("login-pin");
const confirmation = $("login-confirm");
const button = $("login-button");
const message = $("login-message");
let firstSetup = false;

function openDashboard(){
  location.replace("/" + location.hash);
}

async function loadLogin(){
  try {
    const response = await fetch("/api/auth/status", {cache:"no-store", signal:AbortSignal.timeout(5000)});
    if (!response.ok) throw Error("Không đọc được trạng thái Gateway.");
    const state = await response.json();
    if (state.authenticated) {
      openDashboard();
      return;
    }
    firstSetup = state.setup_required;
    $("login-title").textContent = firstSetup ? "Đặt PIN Gateway" : "Đăng nhập";
    $("login-help").textContent = firstSetup
      ? "Chọn PIN từ 8 đến 32 chữ số. Nếu đã đặt PIN Wi-Fi ESP32, ông có thể nhập cùng mã."
      : "Nhập mã PIN để vào Gateway.";
    $("setup-confirmation").hidden = !firstSetup;
    confirmation.disabled = !firstSetup;
    confirmation.required = firstSetup;
    pin.autocomplete = firstSetup ? "new-password" : "current-password";
    button.textContent = firstSetup ? "Lưu PIN và đăng nhập" : "Đăng nhập";
    button.disabled = false;
    pin.focus();
  } catch (error) {
    message.textContent = error.message;
  }
}

$("login-form").onsubmit = async event => {
  event.preventDefault();
  if (button.disabled) return;
  if (firstSetup && pin.value !== confirmation.value) {
    message.textContent = "Hai mã PIN chưa giống nhau.";
    confirmation.focus();
    return;
  }
  button.disabled = true;
  message.textContent = "";
  try {
    const response = await fetch(firstSetup ? "/api/auth/setup" : "/api/auth/login", {
      method:"POST", headers:{"Content-Type":"application/json","X-Gateway-Request":"1"},
      body:JSON.stringify({pin:pin.value}), signal:AbortSignal.timeout(8000)
    });
    if (response.ok) {
      openDashboard();
      return;
    }
    const result = await response.json();
    message.textContent = result.detail || "Không đăng nhập được.";
    if (response.status === 409) await loadLogin();
  } catch {
    message.textContent = "Không liên lạc được với Gateway. Thử lại.";
  } finally {
    pin.value = "";
    confirmation.value = "";
    button.disabled = false;
    pin.focus();
  }
};

loadLogin();
