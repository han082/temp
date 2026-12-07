"use strict";
const $ = id => document.getElementById(id);
let busy = false, updating = false, restarting = false, latest = null;
function display(d) {
  latest=d;
  const device=d.device||{};
  $("ota-panel").hidden = !device.ota_max_bytes;
  if (restarting && !device.ota_active) {
    restarting = false;
    $("ota-message").textContent = "YoloUNO đã kết nối lại. Phiên bản đang chạy " + device.firmware_version + ".";
  }
  const gateway=d.gateway||{state:"WAITING",heartbeat_age_ms:null};
  $("firmware-version").textContent=device.firmware_version||"—";
  $("gateway-status").textContent=({WAITING:"Chưa kết nối",ONLINE:"Đã kết nối",OFFLINE:"Mất kết nối"})[gateway.state]||"Chưa xác định";
  $("gateway-status").classList.toggle("status-online",gateway.state==="ONLINE");
  $("gateway-status").classList.toggle("status-offline",gateway.state!=="ONLINE");
  renderHistory(d.history||[]);
  showHistorySync(d.storage);
  $("free-heap").textContent=device.free_heap==null?"—":Math.round(device.free_heap/1024)+" KB";
  $("ap-clients").textContent=device.ap_clients==null?"—":String(device.ap_clients);
  updateButtons();
  $("connection").textContent = "Đã kết nối";
  $("door-status").textContent = ({OPEN:"Cửa mở", CLOSED:"Cửa đóng"})[d.door_state] || "—";
  $("lock-status").textContent = ({LOCKED:"Đã khóa", UNLOCKED:"Đã mở chốt", UNKNOWN:"Chưa xác định"})[d.lock_state] || "Chưa xác định";
  const storageBlocked=d.storage && (!d.storage.ready || d.storage.error);
  const notice = $("door-notice");
  notice.classList.toggle("warning", Boolean(storageBlocked || d.held_open_alarm || d.access_state === "LOI_SERVO"));
  notice.textContent = d.held_open_alarm ? "Cửa mở quá lâu. Vui lòng đóng cửa để khóa chốt."
    : d.access_state === "CHO_MO" ? "Chốt đã mở. Bạn có thể kéo cửa."
    : d.access_state === "LOI_SERVO" ? "Servo báo lỗi. Kiểm tra thiết bị."
    : storageBlocked ? "Lỗi lưu lịch sử. Chưa thể nhận lượt mở mới."
    : d.lock_state === "LOCKED" ? "Cửa đang khóa"
    : d.sensor_error ? "" : "Chờ khép cửa để khóa chốt.";
  notice.hidden = !notice.textContent;
}
function renderHistory(history){
  const body=$("access-history");body.replaceChildren();
  const labels={FACEID:"Face ID",COREIOT:"Lệnh từ CoreIOT",GATEWAY:"Lệnh từ Gateway",PIN:"Nhập PIN",TEST_USB:"USB thử nghiệm"};
  for(const item of history.slice(0,5)){
    const row=document.createElement("tr");
    const time=item.timestamp_ms?new Date(item.timestamp_ms).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh",hour12:false}):"Chưa đồng bộ giờ";
    const actor=item.reason==="FACEID"?(item.actor||"unknow"):"unknow";
    for(const value of [time,labels[item.reason]||"Không xác định",actor]){const td=document.createElement("td");td.textContent=value;row.append(td);}
    body.append(row);
  }
  if(!history.length){const row=document.createElement("tr"),td=document.createElement("td");td.colSpan=3;td.textContent="Chưa có lịch sử.";row.append(td);body.append(row);}
}
function showHistorySync(storage) {
  const notice = $("history-help");
  let text = "";
  if (storage?.dropped_pending > 0) {
    text = `Đã ghi đè ${storage.dropped_pending} bản ghi trước khi có xác nhận từ Gateway.`;
  } else if (storage?.full && storage.ready && !storage.error) {
    text = "Bộ đệm lịch sử đã đầy. Lượt tiếp theo sẽ thay bản ghi cũ nhất.";
  }
  if (notice.textContent !== text) notice.textContent = text;
  notice.hidden = !text;
}
function updateButtons(){
  const ok=latest && !latest.sensor_error && latest.closed_confirmed && latest.device?.state!=="ERROR";
  const blocked=busy || updating || restarting || latest?.device?.ota_active;
  $("unlock").disabled=blocked || !ok || latest.lock_state!=="LOCKED" || !!(latest.storage && (!latest.storage.ready || latest.storage.error));
  $("lock").disabled=blocked || !ok || latest.lock_state!=="UNLOCKED";
  $("ota-submit").disabled=blocked || !latest?.device?.ota_max_bytes;
  $("ota-file").disabled=updating || restarting;
}
function disconnected() {
  latest=null;updateButtons();
  $("gateway-status").textContent="Chưa xác định";
  for(const id of ["firmware-version","free-heap","ap-clients"])$(id).textContent="—";
  $("gateway-status").classList.toggle("status-online",false);
  $("history-help").hidden=false;
  $("history-help").textContent="Lịch sử chưa cập nhật do mất kết nối.";
  $("connection").textContent = "Mất kết nối";
  $("door-status").textContent = "—";
  $("lock-status").textContent = "Chưa xác định";
  $("door-notice").hidden = false;
  $("door-notice").classList.toggle("warning", true);
  $("door-notice").textContent = "Không đọc được dữ liệu. Kiểm tra kết nối Wi-Fi ESP32; chu trình cửa vẫn chạy trên board.";
}
async function refresh() {
  try {
    if (updating) return;
    const response = await fetch("/api/status", {cache:"no-store", signal:AbortSignal.timeout(4000)});
    if (!response.ok) throw Error("HTTP " + response.status);
    const d = await response.json();
    if (!updating && (!restarting || !d.device?.ota_active)) display(d);
  } catch { if (!updating) disconnected(); }
  finally { setTimeout(refresh, 1000); }
}
refresh();

async function command(action){
  if(busy || !latest)return;
  busy=true;updateButtons();
  try{
    const response=await fetch("/api/command",{method:"POST",headers:{"Content-Type":"application/json","X-SmartDoor":"1"},body:JSON.stringify({action}),signal:AbortSignal.timeout(4000)});
    const d=await response.json();
    if(!response.ok)throw Error(({DOOR_NOT_CLOSED:"Cửa chưa khép ổn định đủ 1 giây.",DEVICE_ERROR:"Thiết bị đang có lỗi.",STORAGE_ERROR:"Lỗi lưu lịch sử. Chưa thể mở cửa.",NOT_READY:"Cửa chưa sẵn sàng.",COMMAND_BUSY:"Đợi một chút rồi thử lại.",INVALID_ORIGIN:"Hãy mở trực tiếp http://192.168.4.1 bằng trình duyệt."})[d.error]||d.error||"Không gửi được lệnh.");
    $("command-message").textContent="Đã gửi yêu cầu. Theo dõi trạng thái chốt để xác nhận.";
  }catch(error){$("command-message").textContent=error.message+" Kết quả có thể chưa xác định; kiểm tra chốt trước khi gửi lại.";}
  finally{busy=false;updateButtons();}
}
$("unlock").onclick=()=>command("OPEN");
$("lock").onclick=()=>command("CLOSE");

$("ota-form").onsubmit=async event=>{
  event.preventDefault();
  if ($("ota-submit").disabled) return;
  const file = $("ota-file").files[0];
  const message = $("ota-message");
  if (!file || !file.name.toLowerCase().endsWith(".bin") ||
      !file.size || file.size > latest.device.ota_max_bytes) {
    message.textContent = "Chọn file firmware .bin có kích thước phù hợp.";
    return;
  }
  updating = true;
  updateButtons();
  message.textContent = "Đang tải và ghi firmware…";
  try {
    const response = await fetch("/api/ota", {
      method: "POST",
      headers: {"Content-Type":"application/octet-stream","X-SmartDoor":"1"},
      body: file,
      signal: AbortSignal.timeout(120000)
    });
    const result = await response.json();
    if (!response.ok || result.result !== "RESTARTING")
      throw Error(({OTA_BUSY:"YoloUNO đang bận. Hãy thử lại.",
                    OTA_INVALID_IMAGE:"File firmware không hợp lệ."})[result.error] ||
                  "YoloUNO từ chối bản cập nhật (" + (result.error || response.status) + ").");
    restarting = true;
    $("ota-file").value = "";
    message.textContent = "Đã ghi firmware. Đợi board khởi động và kết nối lại Wi-Fi YoloUNO.";
  } catch (error) {
    message.textContent = error.message + " Kiểm tra phiên bản đang chạy trước khi thử lại.";
  } finally {
    updating = false;
    updateButtons();
  }
};
