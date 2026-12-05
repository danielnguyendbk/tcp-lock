#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_Fingerprint.h>
#include <ESP32Servo.h>
#include <Keypad.h>
#include <Preferences.h>

// =========================================================================
// 1. CẤU HÌNH PHẦN CỨNG & THAM SỐ
// =========================================================================
const int SERVO_PIN       = 13; // Servo MG90S
const int DOOR_SENSOR_PIN = 4;  // Cảm biến cửa từ (Reed Switch)
const int EXIT_BTN_PIN    = 5;  // Nút bấm mở cửa trong nhà
const int BUZZER_PIN      = 23; // Còi Buzzer 3 chân (VCC->3.3V, I/O->D23)

// Mức logic phần cứng
const bool BUZZER_ACTIVE_LOW = true;  // Còi 3 chân kích mức LOW
const int  DOOR_OPEN_STATE   = HIGH;  // Tách nam châm = HIGH (Mở cửa)
const int  EXIT_BTN_PRESSED  = LOW;   // Nhấn nút = LOW

// Góc Servo
const int SERVO_LOCK_ANGLE   = 0;
const int SERVO_UNLOCK_ANGLE = 90;

// Bảo mật & Giới hạn hệ thống
const char DEFAULT_PIN[]       = "1234"; // Mật khẩu mặc định lần đầu chạy
const uint8_t MAX_FINGER_ID    = 20;     // Giới hạn tạm thời 20 ID (1 -> 20)
const int  MAX_FAILED_ATTEMPTS = 5;      // Sai 5 lần liên tiếp -> khóa tạm thời

// Thời gian nghiệp vụ
const unsigned long AUTO_LOCK_MS         = 5000;                // Tự khóa sau 5s nếu không mở cửa
const unsigned long LOCK_AFTER_CLOSE_MS  = 1500;                // Đóng cửa xong chờ 1.5s rồi tự chốt
const unsigned long LOCKOUT_DURATION_MS  = 15000;               // Khóa phạt 15 giây
const unsigned long MENU_TIMEOUT_MS      = 15000;               // Tự thoát menu sau 15 giây
const unsigned long DOOR_OPEN_TIMEOUT_MS = 5UL * 60UL * 1000UL; // 5 phút (test nhanh đổi thành 10000)

// =========================================================================
// 2. KHỞI TẠO ĐỐI TƯỢNG PHẦN CỨNG & LƯU TRỮ NVS
// =========================================================================
Preferences prefs;
char masterPin[5] = "1234";

LiquidCrystal_I2C* lcd = nullptr;
bool lcdReady   = false;
bool as608Ready = false;
uint16_t savedFingerCount = 0;

HardwareSerial mySerial(2);
Adafruit_Fingerprint finger = Adafruit_Fingerprint(&mySerial);
Servo doorServo;

const byte ROWS = 4;
const byte COLS = 4;
char keys[ROWS][COLS] = {
  {'1', '2', '3', 'A'},
  {'4', '5', '6', 'B'},
  {'7', '8', '9', 'C'},
  {'*', '0', '#', 'D'}
};
byte rowPins[ROWS] = {27, 14, 19, 18};
byte colPins[COLS] = {32, 33, 25, 26};
Keypad keypad = Keypad(makeKeymap(keys), rowPins, colPins, ROWS, COLS);

// =========================================================================
// 3. QUẢN LÝ CÒI KHÔNG CHẶN (NON-BLOCKING BUZZER ENGINE)
// =========================================================================
enum BeepPattern {
  BEEP_NONE,
  BEEP_KEY,      // 1 tiếng cực ngắn khi bấm phím
  BEEP_SUCCESS,  // 1 tiếng gọn khi mở khóa / thao tác thành công
  BEEP_ERROR,    // 3 tiếng khi sai vân tay / sai PIN / thao tác lỗi
  BEEP_LOCKOUT   // 3 hồi dài khi sai đủ 5 lần
};

struct BuzzerController {
  BeepPattern activePattern = BEEP_NONE;
  int stepRemaining = 0;
  bool isOn = false;
  unsigned long onMs = 0;
  unsigned long offMs = 0;
  unsigned long timer = 0;

  // Nhịp cảnh báo nền khi cửa mở quá 5 phút (7 tiếng -> nghỉ 4s -> lặp)
  bool doorAlertActive = false;
  int alertCount = 0;
  bool alertInPause = false;
  bool alertOn = false;
  unsigned long alertTimer = 0;

  void hwSet(bool on) {
    if (BUZZER_ACTIVE_LOW) {
      digitalWrite(BUZZER_PIN, on ? LOW : HIGH);
    } else {
      digitalWrite(BUZZER_PIN, on ? HIGH : LOW);
    }
  }

  void begin() {
    hwSet(false);
    pinMode(BUZZER_PIN, OUTPUT);
    hwSet(false);
  }

  void play(BeepPattern pat) {
    activePattern = pat;
    isOn = true;
    timer = millis();
    switch (pat) {
      case BEEP_KEY:
        stepRemaining = 1; onMs = 30;  offMs = 10;  break;
      case BEEP_SUCCESS:
        stepRemaining = 1; onMs = 130; offMs = 50;  break;
      case BEEP_ERROR:
        stepRemaining = 3; onMs = 200; offMs = 110; break;
      case BEEP_LOCKOUT:
        stepRemaining = 3; onMs = 380; offMs = 150; break;
      default:
        activePattern = BEEP_NONE;
        hwSet(false);
        return;
    }
    hwSet(true);
  }

  void setDoorAlert(bool enable) {
    if (doorAlertActive == enable) return;
    doorAlertActive = enable;
    if (enable) {
      alertCount = 0;
      alertInPause = false;
      alertOn = true;
      alertTimer = millis();
      if (activePattern == BEEP_NONE) hwSet(true);
    } else {
      alertOn = false;
      if (activePattern == BEEP_NONE) hwSet(false);
    }
  }

  void update() {
    unsigned long now = millis();

    // Ưu tiên 1: Âm báo ngắn (phím, mở khóa, báo sai, khóa phạt)
    if (activePattern != BEEP_NONE) {
      if (isOn && (now - timer >= onMs)) {
        hwSet(false);
        isOn = false;
        timer = now;
        stepRemaining--;
        if (stepRemaining <= 0) {
          activePattern = BEEP_NONE;
          if (doorAlertActive) {
            alertInPause = true;
            alertOn = false;
            alertTimer = now;
          }
        }
      } else if (!isOn && (now - timer >= offMs)) {
        hwSet(true);
        isOn = true;
        timer = now;
      }
      return;
    }

    // Ưu tiên 2: Cảnh báo nền khi cửa để mở quá 5 phút (7 tít -> nghỉ 4s)
    if (doorAlertActive) {
      if (alertInPause) {
        if (now - alertTimer >= 4000) {
          alertInPause = false;
          alertCount = 0;
          alertOn = true;
          alertTimer = now;
          hwSet(true);
        }
      } else {
        if (alertOn && (now - alertTimer >= 120)) {
          hwSet(false);
          alertOn = false;
          alertTimer = now;
          alertCount++;
          if (alertCount >= 7) {
            alertInPause = true;
          }
        } else if (!alertOn && (now - alertTimer >= 100)) {
          hwSet(true);
          alertOn = true;
          alertTimer = now;
        }
      }
    }
  }
} buzzer;

// =========================================================================
// 4. QUẢN LÝ LCD CHỐNG CHỚP (AN TOÀN TRÀN MILLIS)
// =========================================================================
struct LcdManager {
  char lastL1[17] = "";
  char lastL2[17] = "";

  bool hasNotify = false;
  char notifL1[17] = "";
  char notifL2[17] = "";
  unsigned long notifStart = 0;
  unsigned long notifDuration = 0;

  void writeLines(const char* l1, const char* l2) {
    if (!lcdReady || !lcd) return;
    char p1[17], p2[17];
    snprintf(p1, sizeof(p1), "%-16.16s", l1);
    snprintf(p2, sizeof(p2), "%-16.16s", l2);

    if (strcmp(p1, lastL1) != 0) {
      lcd->setCursor(0, 0);
      lcd->print(p1);
      strcpy(lastL1, p1);
    }
    if (strcmp(p2, lastL2) != 0) {
      lcd->setCursor(0, 1);
      lcd->print(p2);
      strcpy(lastL2, p2);
    }
  }

  void notify(const char* l1, const char* l2, unsigned long durationMs = 1800) {
    snprintf(notifL1, sizeof(notifL1), "%-16.16s", l1);
    snprintf(notifL2, sizeof(notifL2), "%-16.16s", l2);
    notifStart = millis();
    notifDuration = durationMs;
    hasNotify = true;
    writeLines(notifL1, notifL2);
  }

  bool isShowingNotify() {
    if (!hasNotify) return false;
    if (millis() - notifStart >= notifDuration) {
      hasNotify = false;
      return false;
    }
    writeLines(notifL1, notifL2);
    return true;
  }
} screen;

// =========================================================================
// 5. MÁY TRẠNG THÁI HỆ THỐNG (FINITE STATE MACHINE)
// =========================================================================
enum SystemState {
  STATE_IDLE,
  STATE_PIN_UNLOCK,          // Nhập PIN 4 số + # để mở cửa
  STATE_ADMIN_AUTH,          // Nhập PIN 4 số + # trước khi vào A / B / C
  STATE_ENROLL_CHOOSE_ID,    // Nhập ID (1-20) + # để đăng ký vân tay
  STATE_ENROLL_STEP1,        // Quét vân tay lần 1
  STATE_ENROLL_REMOVE,       // Nhả ngón tay
  STATE_ENROLL_STEP2,        // Quét vân tay lần 2
  STATE_DELETE_CHOOSE_ID,    // Nhập ID (1-20) + # hoặc 0 + # để xóa hết
  STATE_DELETE_ONE_CONFIRM,  // Xác nhận xóa 1 ID bằng #
  STATE_DELETE_ALL_CONFIRM,  // Xác nhận xóa toàn bộ bằng #
  STATE_CHANGE_PIN_NEW,      // Nhập mật khẩu mới 4 số + #
  STATE_CHANGE_PIN_CONFIRM   // Nhập lại mật khẩu mới 4 số + #
};

enum AdminAction {
  ADMIN_NONE,
  ADMIN_ENROLL,
  ADMIN_DELETE,
  ADMIN_CHANGE_PIN
};

SystemState state = STATE_IDLE;
AdminAction pendingAdmin = ADMIN_NONE;
unsigned long stateTimer = 0;

// Buffer nhập liệu bàn phím
char pinInput[5] = "";
uint8_t pinLen = 0;
char newPinTemp[5] = "";

char idInput[3] = "";
uint8_t idLen = 0;

// Biến lưu/xóa vân tay
uint8_t enrollId = 0;
uint8_t deleteTargetId = 0;
unsigned long enrollStepSince = 0;

// Biến khóa & cửa (đã chống kẹt chốt khi cửa đang mở)
bool isUnlocked = false;
unsigned long unlockTime = 0;
bool doorOpenedWhileUnlocked = false;
bool waitingCloseLock = false;
unsigned long doorClosedAt = 0;

bool isDoorOpen = false;
bool lastRawDoor = false;
unsigned long doorDebounceTime = 0;
unsigned long doorOpenedAt = 0;
bool doorLeftOpenAlert = false;

// Biến chống quét sai & chống quét lặp vân tay (an toàn tràn millis)
int failedAttempts = 0;
bool isLockedOut = false;
unsigned long lockoutStart = 0;

bool waitForFingerLift = false;
unsigned long fingerLiftSince = 0;
unsigned long lastFingerPoll = 0;

// Biến nút bấm trong nhà (D5)
bool lastBtnRaw = HIGH;
bool btnHandled = false;
unsigned long btnDebounceTime = 0;

// =========================================================================
// 6. HÀM TIỆN ÍCH PHẦN CỨNG & TRẠNG THÁI
// =========================================================================
bool fingerIdExists(uint8_t id) {
  if (!as608Ready || id < 1 || id > MAX_FINGER_ID) return false;
  return (finger.loadModel(id) == FINGERPRINT_OK);
}

void refreshFingerCount() {
  if (!as608Ready) return;
  if (finger.getTemplateCount() == FINGERPRINT_OK) {
    savedFingerCount = finger.templateCount;
  }
}

void clearInputBuffers() {
  pinLen = 0;
  pinInput[0] = '\0';
  idLen = 0;
  idInput[0] = '\0';
}

void changeState(SystemState next) {
  state = next;
  stateTimer = millis();
  clearInputBuffers();
  if (next == STATE_IDLE) {
    pendingAdmin = ADMIN_NONE;
    newPinTemp[0] = '\0';
    enrollId = 0;
    deleteTargetId = 0;
  }
}

void updateLockout() {
  if (isLockedOut && (millis() - lockoutStart >= LOCKOUT_DURATION_MS)) {
    isLockedOut = false;
    Serial.println("[SECURITY] Het thoi gian khoa tam thoi.");
  }
}

void lockDoor(const char* reason, const char* lcd1, const char* lcd2) {
  doorServo.write(SERVO_LOCK_ANGLE);
  isUnlocked = false;
  doorOpenedWhileUnlocked = false;
  waitingCloseLock = false;
  Serial.printf("[LOCK] Khoa cua (%s)\n", reason);
  screen.notify(lcd1, lcd2, 1300);
}

void unlockDoor(const char* source, const char* lcd1, const char* lcd2) {
  doorServo.write(SERVO_UNLOCK_ANGLE);
  isUnlocked = true;
  unlockTime = millis();
  doorOpenedWhileUnlocked = isDoorOpen;
  waitingCloseLock = false;
  Serial.printf("[ACCESS] GRANTED (%s) -> Mo khoa\n", source);
  screen.notify(lcd1, lcd2, 1800);
  buzzer.play(BEEP_SUCCESS);
}

void registerFailedAttempt(const char* source, const char* errTitle) {
  failedAttempts++;
  Serial.printf("[ACCESS] DENIED (%s) - Sai %d/%d\n", source, failedAttempts, MAX_FAILED_ATTEMPTS);

  if (failedAttempts >= MAX_FAILED_ATTEMPTS) {
    failedAttempts = 0;
    isLockedOut = true;
    lockoutStart = millis();
    Serial.printf("[ALERT] Sai qua %d lan! Khoa tam thoi %lus\n", MAX_FAILED_ATTEMPTS, LOCKOUT_DURATION_MS / 1000);
    char l2[17];
    snprintf(l2, sizeof(l2), "Khoa quet %lus", LOCKOUT_DURATION_MS / 1000);
    screen.notify("SAI QUA 5 LAN!", l2, 2000);
    buzzer.play(BEEP_LOCKOUT);
    changeState(STATE_IDLE);
  } else {
    char l2[17];
    snprintf(l2, sizeof(l2), "Sai lan %d/%d", failedAttempts, MAX_FAILED_ATTEMPTS);
    screen.notify(errTitle, l2, 1500);
    buzzer.play(BEEP_ERROR);
  }
}

// =========================================================================
// 7. XỬ LÝ TỰ ĐỘNG KHÓA, NÚT TRONG NHÀ & CẢM BIẾN CỬA
// =========================================================================
void handleAutoLock() {
  if (!isUnlocked) return;
  unsigned long now = millis();

  // Nếu cửa đang mở -> KHÔNG chốt Servo để tránh đập/kẹt chốt khóa
  if (isDoorOpen) {
    doorOpenedWhileUnlocked = true;
    waitingCloseLock = false;
    return;
  }

  // Trường hợp 1: Người dùng đã mở cửa và vừa đóng cửa lại -> chờ 1.5s rồi chốt
  if (waitingCloseLock) {
    if (now - doorClosedAt >= LOCK_AFTER_CLOSE_MS) {
      lockDoor("DOOR_CLOSED", "CUA DONG -> KHOA", "Trang thai: KHOA");
    }
    return;
  }

  // Trường hợp 2: Đã mở khóa nhưng không mở cửa -> đủ 5s tự chốt lại
  if (now - unlockTime >= AUTO_LOCK_MS) {
    lockDoor("AUTO_LOCK", "TU DONG KHOA!", "Trang thai: KHOA");
  }
}

void handleExitButton() {
  bool raw = digitalRead(EXIT_BTN_PIN);
  if (raw != lastBtnRaw) {
    btnDebounceTime = millis();
    lastBtnRaw = raw;
  }

  if (millis() - btnDebounceTime > 40) {
    if (raw == EXIT_BTN_PRESSED && !btnHandled) {
      btnHandled = true;
      if (state != STATE_IDLE) changeState(STATE_IDLE);
      unlockDoor("EXIT_BUTTON", "MO TU BEN TRONG", "Moi ban ra ngoai");
    } else if (raw != EXIT_BTN_PRESSED) {
      btnHandled = false;
    }
  }
}

void handleDoorSensor() {
  unsigned long now = millis();
  bool rawOpen = (digitalRead(DOOR_SENSOR_PIN) == DOOR_OPEN_STATE);

  if (rawOpen != lastRawDoor) {
    doorDebounceTime = now;
    lastRawDoor = rawOpen;
  }

  if ((now - doorDebounceTime > 60) && (rawOpen != isDoorOpen)) {
    isDoorOpen = rawOpen;
    if (isDoorOpen) {
      doorOpenedAt = now;
      if (isUnlocked) {
        doorOpenedWhileUnlocked = true;
        waitingCloseLock = false;
      }
      Serial.println("[DOOR] Trang thai: OPEN");
    } else {
      Serial.println("[DOOR] Trang thai: CLOSED");
      if (isUnlocked && doorOpenedWhileUnlocked) {
        waitingCloseLock = true;
        doorClosedAt = now;
      }
      if (doorLeftOpenAlert) {
        doorLeftOpenAlert = false;
        buzzer.setDoorAlert(false);
        Serial.println("[ALERT] DOOR_LEFT_OPEN -> RESOLVED (Cua da dong)");
        screen.notify("CUA DA DONG!", "Da tat canh bao", 1500);
      }
    }
  }

  if (isDoorOpen && !doorLeftOpenAlert && (now - doorOpenedAt >= DOOR_OPEN_TIMEOUT_MS)) {
    doorLeftOpenAlert = true;
    buzzer.setDoorAlert(true);
    Serial.println("[ALERT] >>> DOOR_LEFT_OPEN! Cua de mo qua lau! <<<");
  }
}

// =========================================================================
// 8. XỬ LÝ VÂN TAY (CHỐNG QUÉT LẶP & CHỐNG SPAM KHI ẢNH MỜ)
// =========================================================================
void handleFingerprint() {
  if (!as608Ready) return;
  unsigned long now = millis();

  // Trạng thái chờ nhấc tay riêng của quy trình đăng ký
  if (state == STATE_ENROLL_REMOVE) {
    if (now - lastFingerPoll < 80) return;
    lastFingerPoll = now;
    if ((now - enrollStepSince >= 600) && (finger.getImage() == FINGERPRINT_NOFINGER)) {
      changeState(STATE_ENROLL_STEP2);
      Serial.printf("[ENROLL] ID #%d: Dat lai ngon tay lan 2...\n", enrollId);
    }
    return;
  }

  // Chống quét lặp / chống spam chung cho cả chế độ Quét mở cửa và Đăng ký
  if (waitForFingerLift) {
    if (now - lastFingerPoll < 80) return;
    lastFingerPoll = now;
    if (finger.getImage() == FINGERPRINT_NOFINGER) {
      if (fingerLiftSince == 0) {
        fingerLiftSince = now;
      } else if (now - fingerLiftSince >= 200) {
        waitForFingerLift = false;
        fingerLiftSince = 0;
      }
    } else {
      fingerLiftSince = 0;
    }
    return;
  }

  // --- Luồng đăng ký vân tay Lần 1 ---
  if (state == STATE_ENROLL_STEP1) {
    if (now - lastFingerPoll < 80) return;
    lastFingerPoll = now;
    if (finger.getImage() != FINGERPRINT_OK) return;

    stateTimer = now;
    if (finger.image2Tz(1) == FINGERPRINT_OK) {
      buzzer.play(BEEP_KEY);
      enrollStepSince = now;
      state = STATE_ENROLL_REMOVE; // Giữ nguyên enrollId
      Serial.printf("[ENROLL] ID #%d: Chup lan 1 OK. Hay nha ngon tay.\n", enrollId);
    } else {
      buzzer.play(BEEP_ERROR);
      screen.notify("ANH MO! THU LAI", "Nha tay dat lai", 1400);
      waitForFingerLift = true; // Bắt buộc nhấc tay, không spam còi
      fingerLiftSince = 0;
    }
    return;
  }

  // --- Luồng đăng ký vân tay Lần 2 ---
  if (state == STATE_ENROLL_STEP2) {
    if (now - lastFingerPoll < 80) return;
    lastFingerPoll = now;
    if (finger.getImage() != FINGERPRINT_OK) return;

    stateTimer = now;
    if (finger.image2Tz(2) != FINGERPRINT_OK) {
      buzzer.play(BEEP_ERROR);
      screen.notify("ANH MO! THU LAI", "Nha tay dat lai", 1400);
      waitForFingerLift = true;
      fingerLiftSince = 0;
      return;
    }

    if (finger.createModel() != FINGERPRINT_OK) {
      buzzer.play(BEEP_ERROR);
      screen.notify("2 LAN KHONG KHOP", "Thu luu lai nhe", 1800);
      Serial.println("[ENROLL] That bai: 2 lan dat ngon tay khong khop.");
      waitForFingerLift = true;
      fingerLiftSince = 0;
      changeState(STATE_IDLE);
      return;
    }

    if (finger.storeModel(enrollId) == FINGERPRINT_OK) {
      refreshFingerCount();
      char l2[17];
      snprintf(l2, sizeof(l2), "Da luu ID #%d", enrollId);
      screen.notify("LUU THANH CONG!", l2, 2000);
      buzzer.play(BEEP_SUCCESS);
      Serial.printf("[ENROLL] >>> LUU THANH CONG ID #%d (Tong: %d/%d) <<<\n",
                    enrollId, savedFingerCount, MAX_FINGER_ID);
    } else {
      buzzer.play(BEEP_ERROR);
      screen.notify("LOI BO NHO AS608", "Khong luu duoc", 2000);
      Serial.println("[ENROLL] Loi ghi flash AS608.");
    }
    waitForFingerLift = true;
    fingerLiftSince = 0;
    changeState(STATE_IDLE);
    return;
  }

  // --- Luồng quét vân tay mở cửa bình thường ---
  if (state != STATE_IDLE || isLockedOut) return;
  if (now - lastFingerPoll < 120) return;
  lastFingerPoll = now;

  if (finger.getImage() != FINGERPRINT_OK) return;

  // Ảnh mờ -> nhắc đặt lại, không tính lượt sai
  if (finger.image2Tz() != FINGERPRINT_OK) {
    screen.notify("DAT LAI NGON TAY", "Cam bien chua ro", 1000);
    waitForFingerLift = true;
    fingerLiftSince = 0;
    return;
  }

  uint8_t p = finger.fingerFastSearch();
  waitForFingerLift = true;
  fingerLiftSince = 0;

  if (p == FINGERPRINT_OK) {
    failedAttempts = 0;
    char l1[17], l2[17];
    snprintf(l1, sizeof(l1), "DUNG! ID: #%d", finger.fingerID);
    snprintf(l2, sizeof(l2), "Do khop: %d", finger.confidence);
    unlockDoor("FINGERPRINT", l1, l2);
  } else {
    registerFailedAttempt("FINGERPRINT", "SAI VAN TAY!");
  }
}

// =========================================================================
// 9. XỬ LÝ BÀN PHÍM 4x4 (# = ENTER XÁC NHẬN TOÀN BỘ, * = HỦY)
// =========================================================================
void handleKeypad() {
  unsigned long now = millis();

  // Tự thoát về màn hình chính nếu đứng ở menu quá 15 giây
  if (state != STATE_IDLE && (now - stateTimer >= MENU_TIMEOUT_MS)) {
    screen.notify("HET THOI GIAN!", "Quay ve man hinh", 1000);
    changeState(STATE_IDLE);
    return;
  }

  char key = keypad.getKey();
  if (key == NO_KEY) return;

  // Chặn hoàn toàn bàn phím khi đang khóa phạt (không kêu BEEP_KEY đè lên còi báo động)
  if (isLockedOut) return;

  buzzer.play(BEEP_KEY);
  stateTimer = now;
  Serial.printf("[KEYPAD] Phim: %c (State: %d)\n", key, state);

  switch (state) {
    // ---------------------------------------------------------
    // MÀN HÌNH CHÍNH
    // ---------------------------------------------------------
    case STATE_IDLE:
      if (key >= '0' && key <= '9') {
        changeState(STATE_PIN_UNLOCK);
        pinInput[0] = key;
        pinInput[1] = '\0';
        pinLen = 1;
      } else if (key == 'A') {
        if (!as608Ready) {
          screen.notify("LOI AS608!", "Khong the luu VT", 1500);
          buzzer.play(BEEP_ERROR);
          return;
        }
        changeState(STATE_ADMIN_AUTH);
        pendingAdmin = ADMIN_ENROLL;
      } else if (key == 'B') {
        if (!as608Ready) {
          screen.notify("LOI AS608!", "Khong the xoa VT", 1500);
          buzzer.play(BEEP_ERROR);
          return;
        }
        changeState(STATE_ADMIN_AUTH);
        pendingAdmin = ADMIN_DELETE;
      } else if (key == 'C') {
        changeState(STATE_ADMIN_AUTH);
        pendingAdmin = ADMIN_CHANGE_PIN;
      } else if (key == 'D') {
        if (isUnlocked) {
          if (isDoorOpen) {
            screen.notify("DONG CUA TRUOC!", "Khong the khoa", 1500);
            buzzer.play(BEEP_ERROR);
          } else {
            lockDoor("MANUAL_KEY_D", "DA KHOA NGAY!", "Trang thai: KHOA");
          }
        } else {
          char l1[17], l2[17];
          snprintf(l1, sizeof(l1), "VAN TAY: %d/%d", savedFingerCount, MAX_FINGER_ID);
          snprintf(l2, sizeof(l2), "CUA:%-4s KH:KHOA", isDoorOpen ? "MO" : "DONG");
          screen.notify(l1, l2, 2200);
        }
      }
      break;

    // ---------------------------------------------------------
    // NHẬP MẬT KHẨU MỞ CỬA HOẶC XÁC THỰC QUẢN TRỊ (4 SỐ + #)
    // ---------------------------------------------------------
    case STATE_PIN_UNLOCK:
    case STATE_ADMIN_AUTH:
      if (key == '*') {
        screen.notify("DA HUY!", "Quay ve man hinh", 800);
        changeState(STATE_IDLE);
      } else if (key >= '0' && key <= '9') {
        if (pinLen < 4) {
          pinInput[pinLen++] = key;
          pinInput[pinLen] = '\0';
        }
      } else if (key == '#') {
        if (pinLen < 4) {
          screen.notify("CHUA DU 4 SO!", "Nhap du 4 chu so", 1200);
          buzzer.play(BEEP_ERROR);
          return;
        }

        if (strcmp(pinInput, masterPin) == 0) {
          failedAttempts = 0;
          if (state == STATE_PIN_UNLOCK) {
            changeState(STATE_IDLE);
            unlockDoor("PIN_CODE", "MAT KHAU DUNG!", "Moi ban vao nha");
          } else {
            buzzer.play(BEEP_SUCCESS);
            AdminAction act = pendingAdmin;
            if (act == ADMIN_ENROLL) {
              changeState(STATE_ENROLL_CHOOSE_ID);
            } else if (act == ADMIN_DELETE) {
              changeState(STATE_DELETE_CHOOSE_ID);
            } else if (act == ADMIN_CHANGE_PIN) {
              changeState(STATE_CHANGE_PIN_NEW);
            }
          }
        } else {
          const char* src = (state == STATE_PIN_UNLOCK) ? "PIN_CODE" : "ADMIN_PIN";
          changeState(STATE_IDLE);
          registerFailedAttempt(src, "SAI MAT KHAU!");
        }
      }
      break;

    // ---------------------------------------------------------
    // PHÍM A: CHỌN ID ĐĂNG KÝ (1 -> 20) + #
    // ---------------------------------------------------------
    case STATE_ENROLL_CHOOSE_ID:
      if (key == '*') {
        screen.notify("DA HUY LUU!", "Quay ve man hinh", 800);
        changeState(STATE_IDLE);
      } else if (key >= '0' && key <= '9') {
        if (idLen < 2) {
          idInput[idLen++] = key;
          idInput[idLen] = '\0';
        }
      } else if (key == '#') {
        int id = (idLen > 0) ? atoi(idInput) : 0;
        if (id < 1 || id > MAX_FINGER_ID) {
          clearInputBuffers();
          screen.notify("ID KHONG HOP LE!", "Chi nhap 1 - 20", 1500);
          buzzer.play(BEEP_ERROR);
          return;
        }

        if (fingerIdExists((uint8_t)id)) {
          clearInputBuffers();
          char l1[17];
          snprintf(l1, sizeof(l1), "ID#%d DA TON TAI", id);
          screen.notify(l1, "Chon ID khac!", 1800);
          buzzer.play(BEEP_ERROR);
          Serial.printf("[ENROLL] Tu choi: ID #%d da ton tai!\n", id);
          return;
        }

        enrollId = (uint8_t)id;
        waitForFingerLift = false;
        state = STATE_ENROLL_STEP1;
        stateTimer = now;
        clearInputBuffers();
        Serial.printf("[ENROLL] Bat dau luu ID #%d. Dat ngon tay lan 1...\n", enrollId);
      }
      break;

    case STATE_ENROLL_STEP1:
    case STATE_ENROLL_REMOVE:
    case STATE_ENROLL_STEP2:
      if (key == '*') {
        screen.notify("DA HUY LUU!", "Quay ve man hinh", 1000);
        waitForFingerLift = true;
        fingerLiftSince = 0;
        changeState(STATE_IDLE);
      }
      break;

    // ---------------------------------------------------------
    // PHÍM B: CHỌN ID XÓA (1 -> 20) + #, HOẶC 0 + # ĐỂ XÓA HẾT
    // ---------------------------------------------------------
    case STATE_DELETE_CHOOSE_ID:
      if (key == '*') {
        screen.notify("DA HUY XOA!", "Quay ve man hinh", 800);
        changeState(STATE_IDLE);
      } else if (key >= '0' && key <= '9') {
        if (idLen < 2) {
          idInput[idLen++] = key;
          idInput[idLen] = '\0';
        }
      } else if (key == '#') {
        if (idLen == 0) {
          screen.notify("CHUA NHAP ID!", "Nhap 1-20 hoac 0", 1400);
          buzzer.play(BEEP_ERROR);
          return;
        }

        int id = atoi(idInput);
        if (id == 0) {
          refreshFingerCount();
          if (savedFingerCount == 0) {
            screen.notify("BO NHO TRONG!", "Khong co VT nao", 1500);
            buzzer.play(BEEP_ERROR);
            changeState(STATE_IDLE);
          } else {
            changeState(STATE_DELETE_ALL_CONFIRM);
          }
          return;
        }

        if (id < 1 || id > MAX_FINGER_ID) {
          clearInputBuffers();
          screen.notify("ID KHONG HOP LE!", "Chi nhap 1 - 20", 1500);
          buzzer.play(BEEP_ERROR);
          return;
        }

        if (!fingerIdExists((uint8_t)id)) {
          clearInputBuffers();
          char l1[17];
          snprintf(l1, sizeof(l1), "ID #%d KHONG CO!", id);
          screen.notify(l1, "Chua duoc luu", 1800);
          buzzer.play(BEEP_ERROR);
          Serial.printf("[ADMIN] Xoa that bai: ID #%d khong ton tai.\n", id);
          return;
        }

        deleteTargetId = (uint8_t)id;
        state = STATE_DELETE_ONE_CONFIRM;
        stateTimer = now;
        clearInputBuffers();
      }
      break;

    case STATE_DELETE_ONE_CONFIRM:
      if (key == '*') {
        screen.notify("DA HUY XOA!", "Quay ve man hinh", 800);
        changeState(STATE_IDLE);
      } else if (key == '#') {
        if (finger.deleteModel(deleteTargetId) == FINGERPRINT_OK) {
          refreshFingerCount();
          char l2[17];
          snprintf(l2, sizeof(l2), "Da xoa ID #%d", deleteTargetId);
          screen.notify("XOA THANH CONG!", l2, 1800);
          buzzer.play(BEEP_SUCCESS);
          Serial.printf("[ADMIN] Da xoa ID #%d (Con lai: %d/%d)\n",
                        deleteTargetId, savedFingerCount, MAX_FINGER_ID);
        } else {
          screen.notify("LOI XOA VAN TAY", "Thu lai sau", 1500);
          buzzer.play(BEEP_ERROR);
        }
        changeState(STATE_IDLE);
      }
      break;

    case STATE_DELETE_ALL_CONFIRM:
      if (key == '*') {
        screen.notify("DA HUY XOA!", "Quay ve man hinh", 800);
        changeState(STATE_IDLE);
      } else if (key == '#') {
        if (finger.emptyDatabase() == FINGERPRINT_OK) {
          savedFingerCount = 0;
          screen.notify("DA XOA TOAN BO!", "Bo nho trong", 1800);
          buzzer.play(BEEP_SUCCESS);
          Serial.println("[ADMIN] Da xoa TOAN BO van tay trong bo nho AS608.");
        } else {
          screen.notify("LOI XOA BO NHO!", "Thu lai sau", 1500);
          buzzer.play(BEEP_ERROR);
        }
        changeState(STATE_IDLE);
      }
      break;

    // ---------------------------------------------------------
    // PHÍM C: ĐỔI MẬT KHẨU 4 CHỮ SỐ (NHẬP MỚI + # -> XÁC NHẬN + #)
    // ---------------------------------------------------------
    case STATE_CHANGE_PIN_NEW:
      if (key == '*') {
        screen.notify("DA HUY DOI MK!", "Quay ve man hinh", 800);
        changeState(STATE_IDLE);
      } else if (key >= '0' && key <= '9') {
        if (pinLen < 4) {
          pinInput[pinLen++] = key;
          pinInput[pinLen] = '\0';
        }
      } else if (key == '#') {
        if (pinLen < 4) {
          screen.notify("CHUA DU 4 SO!", "Nhap du 4 chu so", 1200);
          buzzer.play(BEEP_ERROR);
          return;
        }
        strcpy(newPinTemp, pinInput);
        changeState(STATE_CHANGE_PIN_CONFIRM);
      }
      break;

    case STATE_CHANGE_PIN_CONFIRM:
      if (key == '*') {
        screen.notify("DA HUY DOI MK!", "Quay ve man hinh", 800);
        changeState(STATE_IDLE);
      } else if (key >= '0' && key <= '9') {
        if (pinLen < 4) {
          pinInput[pinLen++] = key;
          pinInput[pinLen] = '\0';
        }
      } else if (key == '#') {
        if (pinLen < 4) {
          screen.notify("CHUA DU 4 SO!", "Nhap du 4 chu so", 1200);
          buzzer.play(BEEP_ERROR);
          return;
        }
        if (strcmp(pinInput, newPinTemp) == 0) {
          strcpy(masterPin, newPinTemp);
          prefs.putString("pin", masterPin);
          screen.notify("DA DOI MAT KHAU!", "Da luu vao Flash", 2000);
          buzzer.play(BEEP_SUCCESS);
          Serial.println("[ADMIN] Da doi va luu mat khau moi vao bo nho Flash.");
        } else {
          screen.notify("MK KHONG KHOP!", "Vui long thu lai", 1800);
          buzzer.play(BEEP_ERROR);
          Serial.println("[ADMIN] Doi mat khau that bai: 2 lan nhap khong khop.");
        }
        changeState(STATE_IDLE);
      }
      break;
  }
}

// =========================================================================
// 10. HIỂN THỊ LCD THEO TRẠNG THÁI (CHỐNG TRÀN SỐ ÂM)
// =========================================================================
void updateDisplay() {
  if (!lcdReady || screen.isShowingNotify()) return;

  unsigned long now = millis();
  char l1[17], l2[17];

  switch (state) {
    case STATE_IDLE:
      if (doorLeftOpenAlert) {
        screen.writeLines("CANH BAO CUA MO!", "Hay dong cua lai");
      } else if (isLockedOut) {
        unsigned long elapsed = now - lockoutStart;
        unsigned long remain = (elapsed < LOCKOUT_DURATION_MS) ? (LOCKOUT_DURATION_MS - elapsed) : 0;
        unsigned long sec = (remain + 999) / 1000;
        snprintf(l2, sizeof(l2), "Thu lai sau %2lus", sec);
        screen.writeLines("KHOA TAM THOI!", l2);
      } else if (isUnlocked) {
        if (isDoorOpen) {
          screen.writeLines("CUA:MO   KH:MO", "Dong cua de khoa");
        } else if (waitingCloseLock) {
          screen.writeLines("CUA:DONG KH:MO", "Dang tu khoa...");
        } else {
          unsigned long elapsed = now - unlockTime;
          unsigned long remain = (elapsed < AUTO_LOCK_MS) ? (AUTO_LOCK_MS - elapsed) : 0;
          unsigned long sec = (remain + 999) / 1000;
          snprintf(l1, sizeof(l1), "CUA:DONG MO:%2lus", sec);
          screen.writeLines(l1, "D:Khoa ngay");
        }
      } else {
        snprintf(l1, sizeof(l1), "CUA:%-4s KH:KHOA", isDoorOpen ? "MO" : "DONG");
        screen.writeLines(l1, as608Ready ? "Quet VT | A/B/C" : "Nhap MK | D5:Mo");
      }
      break;

    case STATE_PIN_UNLOCK:
    case STATE_ADMIN_AUTH:
    case STATE_CHANGE_PIN_NEW:
    case STATE_CHANGE_PIN_CONFIRM: {
      char stars[5] = "____";
      for (uint8_t i = 0; i < pinLen; i++) stars[i] = '*';
      snprintf(l2, sizeof(l2), "%s  #:OK *:Huy", stars);
      if (state == STATE_PIN_UNLOCK)         screen.writeLines("NHAP MAT KHAU:", l2);
      else if (state == STATE_ADMIN_AUTH)    screen.writeLines("MK QUAN TRI:", l2);
      else if (state == STATE_CHANGE_PIN_NEW) screen.writeLines("NHAP MK MOI(4S):", l2);
      else                                   screen.writeLines("NHAP LAI MK MOI:", l2);
      break;
    }

    case STATE_ENROLL_CHOOSE_ID:
    case STATE_DELETE_CHOOSE_ID: {
      char idShow[3] = "__";
      for (uint8_t i = 0; i < idLen; i++) idShow[i] = idInput[i];
      snprintf(l2, sizeof(l2), "ID:%s #:OK *:Huy", idShow);
      screen.writeLines(state == STATE_ENROLL_CHOOSE_ID ? "LUU ID (1-20):" : "XOA 1-20 | 0:HET", l2);
      break;
    }

    case STATE_ENROLL_STEP1:
      snprintf(l1, sizeof(l1), "LUU ID #%d (L1)", enrollId);
      screen.writeLines(l1, "Dat ngon tay...");
      break;

    case STATE_ENROLL_REMOVE:
      screen.writeLines("DA CHUP LAN 1!", "Nha ngon tay ra");
      break;

    case STATE_ENROLL_STEP2:
      snprintf(l1, sizeof(l1), "LUU ID #%d (L2)", enrollId);
      screen.writeLines(l1, "Dat lai ngon tay");
      break;

    case STATE_DELETE_ONE_CONFIRM:
      snprintf(l1, sizeof(l1), "XOA VAN TAY #%d?", deleteTargetId);
      screen.writeLines(l1, "#:Dong y  *:Huy");
      break;

    case STATE_DELETE_ALL_CONFIRM:
      screen.writeLines("XOA HET VAN TAY?", "#:Dong y  *:Huy");
      break;
  }
}

// =========================================================================
// 11. KIỂM TRA PHẦN CỨNG 1 LẦN LÚC KHỞI ĐỘNG (CHỈ IN SERIAL, KHÔNG QUAY SERVO)
// =========================================================================
byte scanI2C() {
  for (byte addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) return addr;
  }
  return 0;
}

void runStartupCheck() {
  int err = 0;
  Serial.println("\n========== KIEM TRA KET NOI THIET BI ==========");

  // 1. Nạp mật khẩu từ bộ nhớ Flash (NVS)
  prefs.begin("smartlock", false);
  String savedPin = prefs.getString("pin", DEFAULT_PIN);
  if (savedPin.length() == 4) {
    savedPin.toCharArray(masterPin, sizeof(masterPin));
  } else {
    strcpy(masterPin, DEFAULT_PIN);
    prefs.putString("pin", masterPin);
  }
  Serial.println("[OK]  Bo nho Flash   : Da nap mat khau quan tri (4 chu so)");

  // 2. LCD I2C
  Wire.begin(21, 22);
  byte lcdAddr = scanI2C();
  if (lcdAddr != 0) {
    lcd = new LiquidCrystal_I2C(lcdAddr, 16, 2);
    lcd->init();
    lcd->backlight();
    lcd->clear();
    lcdReady = true;
    Serial.printf("[OK]  LCD I2C        : Da nhan (Dia chi 0x%02X)\n", lcdAddr);
  } else {
    lcdReady = false;
    err++;
    Serial.println("[LOI] LCD I2C        : Khong tim thay dia chi I2C!");
  }

  // 3. Cảm biến vân tay AS608
  mySerial.begin(57600, SERIAL_8N1, 16, 17);
  finger.begin(57600);
  delay(200);
  if (finger.verifyPassword()) {
    as608Ready = true;
    refreshFingerCount();
    Serial.printf("[OK]  Van tay AS608  : Da nhan (%d/%d van tay da luu)\n",
                  savedFingerCount, MAX_FINGER_ID);
  } else {
    as608Ready = false;
    err++;
    Serial.println("[LOI] Van tay AS608  : Khong ket noi! Kiem tra 3.3V va D16/D17.");
  }

  // 4. Servo MG90S (giữ nguyên góc 0 độ KHOA, không mở cửa)
  doorServo.attach(SERVO_PIN);
  doorServo.write(SERVO_LOCK_ANGLE);
  if (doorServo.attached()) {
    Serial.printf("[OK]  Servo MG90S    : Da nhan tren D%d (Giu KHOA 0 do)\n", SERVO_PIN);
  } else {
    err++;
    Serial.printf("[LOI] Servo MG90S    : Loi khoi tao PWM tren D%d\n", SERVO_PIN);
  }

  // 5. Còi Buzzer Active-Low
  buzzer.begin();
  Serial.printf("[OK]  Coi Buzzer     : Da khoi tao D%d (Active-Low, im lang)\n", BUZZER_PIN);

  // 6. Cảm biến cửa từ (D4)
  isDoorOpen = (digitalRead(DOOR_SENSOR_PIN) == DOOR_OPEN_STATE);
  lastRawDoor = isDoorOpen;
  if (isDoorOpen) doorOpenedAt = millis();
  Serial.printf("[OK]  Cam bien tu D4 : Trang thai ban dau = %s\n", isDoorOpen ? "MO" : "DONG");

  // 7. Nút bấm trong nhà (D5) & Bàn phím 4x4
  lastBtnRaw = digitalRead(EXIT_BTN_PIN);
  if (lastBtnRaw == EXIT_BTN_PRESSED) {
    err++;
    Serial.println("[LOI] Nut trong nha  : Chan D5 dang bi ket/cham GND!");
  } else {
    Serial.println("[OK]  Nut trong nha  : Chan D5 san sang");
  }

  char stuckKey = keypad.getKey();
  if (stuckKey != NO_KEY) {
    err++;
    Serial.printf("[LOI] Ban phim 4x4   : Phim '%c' dang bi ket!\n", stuckKey);
  } else {
    Serial.println("[OK]  Ban phim 4x4   : San sang");
  }

  Serial.println("-----------------------------------------------");
  if (err == 0) {
    Serial.println("KET QUA: Tat ca thiet bi OK 100% - San sang hoat dong.");
  } else {
    Serial.printf("KET QUA: Phat hien %d loi phan cung!\n", err);
  }
  Serial.println("===============================================\n");
}

// =========================================================================
// 12. SETUP & LOOP
// =========================================================================
void setup() {
  Serial.begin(115200);
  delay(300);

  pinMode(DOOR_SENSOR_PIN, INPUT_PULLUP);
  pinMode(EXIT_BTN_PIN, INPUT_PULLUP);

  runStartupCheck();
}

void loop() {
  updateLockout();     // 1. Kiểm tra hết thời gian khóa phạt 15s
  buzzer.update();     // 2. Điều khiển nhịp còi không chặn
  handleExitButton();  // 3. Nút mở cửa từ bên trong (D5)
  handleDoorSensor();  // 4. Cảm biến cửa từ (D4) & cảnh báo 5 phút
  handleAutoLock();    // 5. Tự động khóa an toàn (không chốt khi cửa đang mở)
  handleKeypad();      // 6. Bàn phím 4x4 (# = Enter, * = Hủy)
  handleFingerprint(); // 7. Quét & đăng ký vân tay chống lặp
  updateDisplay();     // 8. Cập nhật LCD chống chớp & chống tràn số
}