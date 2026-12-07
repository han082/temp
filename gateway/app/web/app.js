"use strict";
const $ = id => document.getElementById(id);
let signedIn = true, timer = null, busy = false, refreshing = false, generation = 0, device = null, commandNotice = "";
let recentHistorySequence = 0, renderedHistorySequence = 0;
let historyState = {page:1,pages:1,snapshot:null}, historyRequest = 0, historyLoading = false;
const pages = {
 overview: ["Tổng quan cửa", "Điều khiển cửa và xem tình trạng thiết bị."],
 users: ["Người dùng", "Đăng ký khuôn mặt và quản lý quyền mở cửa."],
 ai: ["Nhận diện khuôn mặt", "Tự mở cửa khi nhận diện được người còn quyền."],
 history: ["Lịch sử truy cập", "Lọc và tra cứu các sự kiện đã lưu."],
 settings: ["Cài đặt Gateway", "Đổi PIN Wi-Fi và xem kết nối thiết bị."]
};
function currentPage(){return Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : "overview";}
function navigate() {
 const page = currentPage();
 const cameraSlot = ["overview", "users", "ai"].includes(page) ? page : "overview";
 const panel = $("camera-panel"), slot = $(cameraSlot + "-camera");
 if (panel.parentNode !== slot) slot.append(panel);
 document.querySelectorAll("[data-view]").forEach(el => el.hidden = el.dataset.view !== page);
 document.querySelectorAll("[data-page]").forEach(el => { el.classList.toggle("active", el.dataset.page === page); if(el.dataset.page === page) el.setAttribute("aria-current", "page"); else el.removeAttribute("aria-current"); });
 [$("page-title").textContent, $("page-description").textContent] = pages[page];
}
document.querySelectorAll("[data-page], [data-goto]").forEach(el => el.onclick = () => { location.hash = el.dataset.page || el.dataset.goto; });
window.addEventListener("hashchange", () => {
 navigate();
 updatePreview();
 if(signedIn) {
  loadHistory();
  refresh();
 }
}); navigate();
function legacyHistoryFull(storage) {
 return storage?.full && storage.dropped_pending == null;
}
function buttons() {
 const ready=signedIn && !busy && device?.connection_state==="ONLINE" && !device.ota_active && !featureBusy.has("ota");
 const sensorOK=!device?.sensor_error && device?.closed_confirmed;
 const storage=device?.storage;
 $("unlock").disabled=!ready || !sensorOK || device.lock_state!=="LOCKED" || !!(storage && (!storage.ready || storage.error || legacyHistoryFull(storage)));
 $("lock-button").disabled=!ready || !sensorOK || device.lock_state!=="UNLOCKED";
 $("refresh").disabled=!signedIn || busy;
 $("logout").disabled=!signedIn || busy || featureBusy.has("pin");
 $("save-pin").disabled=!ready || featureBusy.has("pin");
 $("ota-submit").disabled=!ready || !device.ota_max_bytes;
}
function showDoorNotice(d) {
 const notice = $("control-help");
 let text = "Chưa đọc được trạng thái cửa.";
 let warning = false;

 if (d && d.connection_state !== "ONLINE") {
  text = d.connection_state === "OFFLINE" ? "Mất kết nối với YoloUNO." : "Chưa kết nối với YoloUNO.";
 } else if (d?.held_open_alarm === true) {
  text = "Cửa mở quá lâu. Vui lòng đóng cửa để khóa chốt.";
  warning = true;
 } else if (d?.controller_state === "CHO_MO") {
  text = "Chốt đã mở. Bạn có thể kéo cửa.";
 } else if (d?.controller_state === "LOI_SERVO") {
  text = "Servo báo lỗi. Kiểm tra thiết bị.";
  warning = true;
 } else if (d?.storage && (!d.storage.ready || d.storage.error)) {
  text = "Lỗi lưu lịch sử. Chưa thể nhận lượt mở mới.";
  warning = true;
 } else if (legacyHistoryFull(d?.storage)) {
  text = "Firmware hiện tại cần đồng bộ lịch sử để mở cửa.";
  warning = true;
 } else if (d?.lock_state === "LOCKED") {
  text = "Cửa đang khóa";
 } else if (d?.lock_state === "UNLOCKED") {
  text = "Chờ khép cửa để khóa chốt.";
 }

 if (notice.textContent !== text) notice.textContent = text;
 notice.classList.toggle("warning", warning);
}
function showHistorySync(d) {
 const storage = d?.storage;
 const warnings = [];
 if (d?.event_sync_error) warnings.push("Đồng bộ lịch sử gặp lỗi (" + d.event_sync_error + ").");
 if (storage?.dropped_pending > 0) {
  warnings.push(`YoloUNO đã ghi đè ${storage.dropped_pending} bản ghi trước khi nhận xác nhận.`);
 } else if (storage?.full && storage.ready && !storage.error && !legacyHistoryFull(storage)) {
  warnings.push("Bộ đệm lịch sử đã đầy. Lượt tiếp theo sẽ thay bản ghi cũ nhất.");
 }
 if (d?.history_missing > 0) warnings.push(`Lịch sử Gateway thiếu ${d.history_missing} sự kiện do bộ đệm đã đầy.`);
 const text = warnings.join(" ");
 for (const id of ["overview-history-warning", "history-sync-warning"]) {
  const notice = $(id);
  if (notice.textContent !== text) notice.textContent = text;
  notice.hidden = !text;
 }
 $("sync-status").textContent = [storage && `${storage.pending}/${storage.capacity} sự kiện chờ đồng bộ`, text].filter(Boolean).join(" · ") || "—";
}
function showDevice(d){
 device=d;
 const online=d.connection_state==="ONLINE";
 showDoorNotice(d);
 showHistorySync(d);
 $("device-id").textContent=d.device_id||"—";
 $("device-link").textContent=online?"Đã kết nối YoloUNO":"Chưa có kết nối YoloUNO hoạt động";
 const firmwareVersion = online ? d.firmware_version || "—" : "—";
 $("firmware-version").textContent=firmwareVersion;
 $("ota-version").textContent=firmwareVersion;
 const boardStatus=({ONLINE:"Đã kết nối",OFFLINE:"Mất kết nối",WAITING:"Chưa kết nối"})[d.connection_state]||"Chưa xác định";
 const portStatus=online?d.serial_port:({
  SERIAL_PORT_NOT_FOUND:"Chưa thấy cổng YoloUNO",
  SERIAL_PORT_AMBIGUOUS:"Có nhiều cổng phù hợp. Chọn COM trong gateway/.env"
 })[d.last_error];
 $("board-link").textContent=[boardStatus,portStatus].filter(Boolean).join(" · ");
}
const labels = {COMMAND_REQUESTED:"Yêu cầu điều khiển",COMMAND_RESULT:"Kết quả điều khiển",COMMAND_REJECTED:"Lệnh bị từ chối",UNLOCK:"Mở khóa",LOCK:"Khóa",ACCESS_EVENT:"Sự kiện chốt cửa",EXECUTED:"Đã gửi lệnh điều khiển",FAILED:"Bị từ chối / thất bại",UNKNOWN:"Chưa xác định",NOT_SENT:"Chưa gửi"};
const methodLabels = {AUTO_OPEN:"Tự mở cửa",AUTO_CLOSED:"Tự khóa khi cửa khép",AUTO_TIMEOUT:"Tự khóa sau 60 giây chờ mở"};
function renderRows(id, events, emptyText) {
 const body = $(id);
 body.replaceChildren();
 for (const event of events) {
  const time = event.timestamp
   ? new Date(event.timestamp).toLocaleString("vi-VN", {timeZone: "Asia/Ho_Chi_Minh"})
   : "Chưa đồng bộ giờ";
  const method = methodLabels[event.method] || event.method;
  const detail = event.event_type === "ACCESS_EVENT"
   ? method + " · " + event.actor
   : event.command_id || event.guest_id || event.actor || "—";
  const values = [
   time,
   labels[event.event_type] || event.event_type,
   labels[event.action] || "—",
   labels[event.command_result] || event.decision || event.reason || "—",
   detail
  ];
  const row = document.createElement("tr");
  for (const value of values) {
   const cell = document.createElement("td");
   cell.textContent = value;
   cell.title = value;
   row.append(cell);
  }
  body.append(row);
 }
 if (!events.length) {
  const row = document.createElement("tr");
  const cell = document.createElement("td");
  cell.colSpan = 5;
  cell.className = "empty";
  cell.textContent = emptyText;
  row.append(cell);
  body.append(row);
 }
}
function goToLogin(){
 if(!signedIn)return;
 signedIn=false;
 generation++;
 clearInterval(timer);
 timer=null;
 updatePreview();
 location.replace("/login"+location.hash);
}
async function api(path, options = {}) {
 const requestedGeneration = generation;
 const {timeout = 12000, headers = {}, ...request} = options;
 const response = await fetch(path, {...request, signal:AbortSignal.timeout(timeout), headers:{"Content-Type":"application/json","X-Gateway-Request":"1",...headers}});
 if (requestedGeneration !== generation) throw Error("Phiên kết nối đã thay đổi.");
 if (!response.ok) {
  if (response.status === 401) { goToLogin(); throw Error("Phiên đăng nhập đã hết hạn."); }
  const body=await response.json().catch(()=>({}));
  throw Error(typeof body.detail==="string"?body.detail:"Yêu cầu không thành công (HTTP " + response.status + ").");
 }
 return response.json();
}
async function refresh() {
 if (refreshing || !signedIn) return;
 const requestedGeneration = generation; refreshing = true; buttons();
 const historySequence = ++recentHistorySequence;
 const recentHistory = currentPage()==="overview"
  ? api("/api/events?limit=5").catch(()=>null) : null;
 try {
  const status = await api("/api/status");
  if (!signedIn || requestedGeneration !== generation) return;
  showDevice(status.device);
  $("lock").textContent = ({LOCKED:"Đang khóa",UNLOCKED:"Đang mở khóa"})[status.device.lock_state] || "Chưa xác định";
  $("door").textContent = ({OPEN:"Cửa mở",CLOSED:"Cửa đóng"})[status.device.door_state] || "—";
  $("message").textContent = commandNotice;
  buttons();
  await refreshFeatures(status, requestedGeneration);
 } catch (error) {
  if (requestedGeneration !== generation) return;
  $("message").textContent = error.message;
  device=null; faceReady=false; updatePreview(); $("board-link").textContent="Chưa xác định";
  $("firmware-version").textContent="—";
  $("ota-version").textContent="—";
  showDoorNotice(null);
  showHistorySync(null);
  $("lock").textContent = "Chưa xác định"; $("door").textContent = "—";
 } finally { refreshing = false; buttons(); }
 if(recentHistory){
  recentHistory.then(recent=>{
   if(recent && signedIn && generation===requestedGeneration && currentPage()==="overview"
      && historySequence>renderedHistorySequence){
    renderedHistorySequence = historySequence;
    renderRows("recent-events", recent, "Chưa có hoạt động.");
   }
  });
 }
}
$("logout").onclick=async()=>{
 try{
  await api("/api/auth/logout",{method:"POST"});
  goToLogin();
 }catch(error){
  if(signedIn)$("message").textContent=error.message;
 }
};
$("refresh").onclick = () => Promise.all([refresh(), loadHistory()]);
async function command(action) {
 if(busy || !signedIn || $(action==="UNLOCK"?"unlock":"lock-button").disabled) return;
 busy = true; buttons();
 try {
  const result=await api("/api/door/command", {method:"POST",body:JSON.stringify({command_id:crypto.randomUUID(),action,expires_at:new Date(Date.now()+30000).toISOString()})});
  await refresh();
  commandNotice=({EXECUTED:result.code==="EXECUTED_LOG_UNCERTAIN"?"Đã gửi lệnh servo nhưng chưa xác nhận lưu lịch sử. Kiểm tra thiết bị.":result.code==="ALREADY_IN_STATE"?"Cửa đã ở trạng thái yêu cầu.":"",FAILED:"Thiết bị từ chối lệnh: "+(result.code||"FAILED"),NOT_SENT:"Lệnh chưa được gửi: "+(result.code||"NOT_SENT"),UNKNOWN:"Chưa xác định kết quả. Kiểm tra trạng thái và nhật ký trước khi gửi lệnh mới."})[result.command_result]??"Chưa xác định kết quả.";
  if(result.command_result==="UNKNOWN")commandNotice+=" Mã lệnh: "+result.command_id;
  $("message").textContent=commandNotice;
 } catch(error) { commandNotice=error.message + " Kiểm tra nhật ký trước khi gửi lại."; $("message").textContent=commandNotice; }
 finally {busy = false;buttons();}
}
$("unlock").onclick = () => command("UNLOCK"); $("lock-button").onclick = () => command("LOCK");

const featureBusy = new Set();
let frameURL = null, pinCheck = null, faceReady = false;
let previewEnabled = false, previewTimer = null, framePending = false, previewRevision = 0;
let collectingSamples = false;
const cameraPages = ["overview", "users", "ai"];
const qualityLabels = {
 READY: "Khuôn mặt đủ rõ",
 NO_FACE: "Đưa khuôn mặt vào giữa khung",
 MULTIPLE_FACES: "Chỉ để một người trong khung",
 TOO_FAR: "Tiến gần camera hơn",
 OUT_OF_FRAME: "Giữ trọn khuôn mặt trong hình",
 LIGHTING: "Hướng mặt về nơi có ánh sáng đều",
 BLUR: "Giữ đầu yên để hình rõ hơn"
};
const post = (url, data, method="POST") => api(url, {method, body:JSON.stringify(data)});

function historyURL(page, snapshot){
 const params=new URLSearchParams({page});
 if(snapshot!==null)params.set("snapshot",snapshot);
 for(const [id,key] of [["event-since","since"],["event-until","until"]]){
  const value=$(id).value;
  if(value)params.set(key,new Date(value).toISOString());
 }
 for(const filter of ["action","outcome"]){
  const value=$("event-"+filter).value;
  if(value)params.set(filter,value);
 }
 const query=$("event-search").value.trim().toLocaleLowerCase("vi");
 if(query){
  params.set("q",query);
  for(const [code,label] of Object.entries(labels))
   if(label.toLocaleLowerCase("vi").includes(query))params.append("label_type",code);
 }
 return "/api/events/page?"+params;
}

function historyButtons(){
 $("history-prev").disabled=historyLoading || historyState.page<=1;
 $("history-next").disabled=historyLoading || historyState.page>=historyState.pages;
 $("history-page").textContent="Trang "+historyState.page+" / "+historyState.pages;
}

async function loadHistory(page=1,snapshot=null){
 if(!signedIn || currentPage()!=="history")return;
 const request=++historyRequest;
 historyLoading=true;
 historyButtons();
 try{
  const data=await api(historyURL(page,snapshot));
  if(request!==historyRequest || currentPage()!=="history" || !signedIn)return;
  historyState={page:data.page,pages:data.pages,snapshot:data.snapshot};
  renderRows("events",data.items,"Không có sự kiện phù hợp.");
  const offset=(data.page-1)*data.page_size;
  $("event-count").textContent=data.total ? (offset+1)+"–"+(offset+data.items.length)+" / "+data.total+" sự kiện" : "0 sự kiện";
 }catch(error){
  if(request!==historyRequest || currentPage()!=="history" || !signedIn)return;
  historyState={page:1,pages:1,snapshot:null};
  renderRows("events",[],error.message);
  $("event-count").textContent="Không tải được lịch sử.";
 }finally{
  if(request===historyRequest){
   historyLoading=false;
   historyButtons();
  }
 }
}
$("event-search").addEventListener("input",()=>loadHistory());
for(const id of ["event-action","event-since","event-until","event-outcome"])
 $(id).addEventListener("change",()=>loadHistory());
$("history-prev").onclick=()=>loadHistory(historyState.page-1,historyState.snapshot);
$("history-next").onclick=()=>loadHistory(historyState.page+1,historyState.snapshot);

function showFrame(blob){
 if(frameURL)URL.revokeObjectURL(frameURL);
 frameURL=blob?URL.createObjectURL(blob):null;
 const img=$("camera-frame");
 img.hidden=!frameURL;
 if(frameURL)img.src=frameURL;
 else img.removeAttribute("src");
}

function setSampleCount(samples){
 $("sample-count").textContent=samples+" / 3";
 $("sample-progress").value=samples;
}

function canPreview(){
 return signedIn && faceReady && previewEnabled && cameraPages.includes(currentPage()) && !document.hidden;
}

async function fetchFrame(){
 if(!canPreview() || framePending)return;
 const id=generation, revision=previewRevision;
 framePending=true;
 try{
  const response=await fetch("/api/face/frame",{
   cache:"no-store",signal:AbortSignal.timeout(1500)
  });
  const image=response.ok?await response.blob():null;
  if(id!==generation || revision!==previewRevision || !canPreview())return;
  if(response.status===401){goToLogin();return;}
  if(!image){
   showFrame(null);
   $("camera-hint").textContent="Đang chờ hình từ camera";
   $("camera-hint").setAttribute("data-ready","false");
   return;
  }
  showFrame(image);
  const quality=response.headers.get("X-Face-Quality");
  $("camera-hint").textContent=qualityLabels[quality]||"Đang xem webcam";
  $("camera-hint").setAttribute("data-ready",String(quality==="READY"));
  if(collectingSamples){
   const value=response.headers.get("X-Face-Samples");
   const samples=value===null?NaN:Number(value);
   if(Number.isInteger(samples)&&samples>=0&&samples<=3)setSampleCount(samples);
  }
 }catch{
  if(id===generation && revision===previewRevision && canPreview()){
   showFrame(null);
   $("camera-hint").textContent="Đang chờ lại hình từ camera";
   $("camera-hint").setAttribute("data-ready","false");
  }
 }finally{framePending=false;}
}

function updatePreview(){
 const button=$("show-camera");
 button.disabled=!signedIn || !faceReady;
 button.textContent=previewEnabled?"Ẩn hình":"Hiện hình";
 button.setAttribute("aria-pressed",String(previewEnabled));
 if(canPreview()){
  if(previewTimer===null){
   $("camera-hint").textContent="Đang lấy hình";
   previewTimer=setInterval(fetchFrame,250);
   fetchFrame();
  }
  return;
 }
 if(previewTimer!==null){
  clearInterval(previewTimer);
  previewTimer=null;
 }
 previewRevision++;
 showFrame(null);
 $("camera-hint").textContent="Hình đang ẩn";
 $("camera-hint").setAttribute("data-ready","false");
}

function displayFaceTest(result){
 $("face-result").setAttribute("data-match",String(!!result?.matched));
 $("face-result-title").textContent=result?.matched?result.name:result?"Chưa khớp thành viên":"Chưa kiểm tra";
 const detail=result?.matched
  ? "Điểm "+result.score.toFixed(3)+" · Ngưỡng "+result.threshold.toFixed(2)
  : result ? (qualityLabels[result.quality] && result.quality!=="READY"
   ? qualityLabels[result.quality] : "Khuôn mặt chưa đạt điều kiện khớp với hồ sơ đang hoạt động.")
   : "Kết quả sẽ hiện tại đây.";
 $("face-result-detail").textContent=detail;
}

function row(container, title, details, controls=[]){
 const entry=document.createElement("article");
 entry.className="feature-row";
 const name=document.createElement("strong"), detail=document.createElement("span");
 name.textContent=title; detail.textContent=details; detail.className="feature-detail";
 entry.append(name,detail,...controls);
 container.append(entry);
}
function action(text, run){
 const button=document.createElement("button"); button.type="button";
 button.className="secondary";button.textContent=text;button.onclick=run;
 return button;
}
async function changeFeature(key, message, operation){
 if(!signedIn || featureBusy.has(key))return;
 const id=generation;
 featureBusy.add(key);buttons();
 try {await operation(id);}
 catch(error){if(id===generation)$(message).textContent=error.message;}
 finally {featureBusy.delete(key);buttons();if(id===generation && key==="users")await refresh();}
}

function usersList(users){
 const list=$("user-list");
 if(document.activeElement?.tagName==="INPUT" && list.contains?.(document.activeElement))return;
 list.replaceChildren();
 for(const user of users){
  const name=document.createElement("input");name.value=user.name;name.maxLength=63;
  name.setAttribute("aria-label","Tên thành viên");
  const update=data=>changeFeature("users","enroll-status",async id=>{
   await post("/api/users/"+user.id,data,"PATCH");
   if(id===generation)name.blur();
  });
  const remove=()=>{if(confirm("Xóa hồ sơ và dữ liệu khuôn mặt của "+user.name+"?"))
   changeFeature("users","enroll-status",async id=>{
    await api("/api/users/"+user.id,{method:"DELETE"});
    if(id===generation){document.activeElement?.blur();await refresh();}
   });};
  row(list,user.name,user.active?"Được cấp quyền":"Đã thu hồi",[
   name,action("Lưu tên",()=>update({name:name.value.trim()})),
   action(user.active?"Thu hồi":"Cấp lại",()=>update({active:!user.active})),action("Xóa",remove)
  ]);
 }
 if(!users.length)list.textContent="Chưa có thành viên.";
}

async function refreshFeatures(status, id){
 const d=status.device, face=status.face||{}, cloud=status.coreiot||{}, stats=status.stats||{};
 faceReady=!!face.enabled;
 $("enroll-button").disabled=!faceReady || face.enrolling || featureBusy.has("enroll");
 $("face-test").disabled=!faceReady || face.enrolling || featureBusy.has("face");
 updatePreview();
 $("face-card").textContent=face.enrolling?"Đang lấy mẫu":face.enabled?"Đang nhận diện":face.reason==="STARTING"?"Đang khởi động":"Chưa sẵn sàng";
 $("cloud-card").textContent=cloud.connected?"Đã kết nối":cloud.transport_configured?"Mất kết nối":"Chưa cấu hình";
 $("cloud-link").textContent=$("cloud-card").textContent+(cloud.error?" · "+cloud.error:"");
 $("access-stats").textContent="Mở chốt "+(stats.opened||0)+" · Kết quả chưa rõ "+(stats.unconfirmed||0);
 $("face-model").textContent=face.model||"—";
 $("face-latency").textContent=face.latency_ms==null?"—":face.latency_ms+" ms";
 $("face-threshold").textContent=face.threshold==null?"—":face.threshold.toFixed(2);
 $("ai-result").textContent=({WAITING:"Đang chờ",GRANTED:"Lần gần nhất đã cấp quyền",DATABASE_ERROR:"Lỗi dữ liệu FaceID"})[face.decision]||"—";
 $("camera-state").textContent=face.enabled?"Webcam sẵn sàng":({CAMERA_DISABLED:"Webcam đang tắt",STARTING:"Đang khởi động webcam",INSTALL_MODELS_AND_OPENCV:"Thiếu OpenCV hoặc file model",CAMERA_OR_MODEL_ERROR:"Không mở được webcam hoặc model"})[face.reason]||"Không có hình webcam";
 $("pin-version").textContent=d.pin_version??"—";
 if(pinCheck && Number.isInteger(d.pin_version))
  $("pin-message").textContent="Chưa xác định yêu cầu trước. Phiên bản lúc gửi "+(pinCheck.pin_version_before??"—")+", hiện tại "+d.pin_version+". Xác nhận bằng cách thử kết nối ESP32 với PIN mới.";
 const page=currentPage();
 try {
  if(page==="users" && !featureBusy.has("users")){
   const list=await api("/api/users");
   if(id===generation && currentPage()===page)usersList(list);
  }
  if(page==="settings" && !featureBusy.has("pin")){
   const pinStatus=await api("/api/settings/access-pin");
   if(id===generation && !featureBusy.has("pin") && !$("pin-message").textContent && pinStatus.last_update){
    const last=pinStatus.last_update;
    if(last.command_result==="UNKNOWN")pinCheck=last;
    else if(last.code==="PIN_SAVED")$("pin-message").textContent="Lần cập nhật gần nhất được ESP32 xác nhận ở phiên bản "+last.pin_version+".";
    else $("pin-message").textContent="Lần cập nhật gần nhất chưa được xác nhận · "+last.code;
   }
  }
 }catch(error){
  if(id===generation && page==="users")$("enroll-status").textContent=error.message;
 }
}

$("pin-form").onsubmit=e=>{
 e.preventDefault();
 const pin=$("new-pin").value, confirmPin=$("confirm-pin").value;
 if(pin!==confirmPin){$("pin-message").textContent="Hai PIN chưa giống nhau.";return;}
 $("new-pin").value="";$("confirm-pin").value="";pinCheck=null;
 changeFeature("pin","pin-message",async id=>{
  $("pin-message").textContent="Đang đồng bộ PIN…";
  const result=await post("/api/settings/access-pin",{pin},"PUT");
  if(id!==generation)return;
  if(result.gateway_pin_updated){
   goToLogin();
   return;
  }
  if(result.code==="PIN_SAVED")$("pin-message").textContent="ESP32 đã lưu PIN mới. Gateway gặp lỗi lưu và vẫn dùng PIN đăng nhập trước đó.";
  else if(result.command_result==="UNKNOWN"){pinCheck=result;$("pin-message").textContent="Chưa xác định ESP32 đã lưu PIN hay chưa.";}
  else $("pin-message").textContent="ESP32 chưa xác nhận đổi PIN · "+result.code;
  await refresh();
 });
};
$("ota-form").onsubmit=e=>{
 e.preventDefault();
 if ($("ota-submit").disabled) return;
 const file = $("ota-file").files[0];
 const message = $("ota-message");
 if (!file || !file.name.toLowerCase().endsWith(".bin") || !file.size || file.size > device.ota_max_bytes) {
  message.textContent = "Chọn file .bin có kích thước phù hợp.";
  return;
 }
 return changeFeature("ota","ota-message",async id=>{
  message.textContent="Đang gửi firmware qua USB và chờ YoloUNO khởi động lại…";
  const result=await api("/api/settings/firmware",{
   method:"POST", headers:{"Content-Type":"application/octet-stream"}, body:file, timeout:480000
  });
  if(id===generation){
   $("ota-file").value="";
   message.textContent="YoloUNO đang chạy phiên bản "+result.firmware_version+".";
   await refresh();
  }
 });
};

$("enroll-form").onsubmit=e=>{
 e.preventDefault();
 return changeFeature("enroll","enroll-status",async id=>{
  $("enroll-button").disabled=true;
  collectingSamples=true;
  setSampleCount(0);
  previewEnabled=true;
  updatePreview();
  $("enroll-status").textContent="Đang lấy mẫu webcam…";
  try{
   await post("/api/users/enroll",{name:$("enroll-name").value,consent:$("enroll-consent").checked});
   if(id===generation){
    collectingSamples=false;
    setSampleCount(3);
    e.target.reset();
    $("enroll-status").textContent="Đã đăng ký thành viên.";
    await refresh();
   }
  }finally{
   if(id===generation){
    collectingSamples=false;
    $("enroll-button").disabled=!faceReady;
   }
  }
 });
};
$("face-test").onclick=()=>changeFeature("face","face-message",async id=>{
 $("face-test").disabled=true;
 $("face-message").textContent="";
 try{
  const result=await post("/api/face/test",{});
  if(id===generation)displayFaceTest(result);
 }catch(error){
  if(id===generation)displayFaceTest(null);
  throw error;
 }finally{
  if(id===generation)$("face-test").disabled=!faceReady;
 }
});
$("show-camera").onclick=()=>{
 previewEnabled=!previewEnabled;
 updatePreview();
};
document.addEventListener?.("visibilitychange",updatePreview);
renderRows("recent-events",[],"Chưa có hoạt động.");buttons();
function startDashboard(){
 const update=()=>Promise.all([
  refresh(),
  historyState.page===1 && !historyLoading ? loadHistory() : null
 ]);
 timer=setInterval(update,2000);
 return update();
}
startDashboard();
