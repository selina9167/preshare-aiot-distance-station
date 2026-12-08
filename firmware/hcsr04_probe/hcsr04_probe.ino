/*
 * HC-SR04 Probe — 診斷用
 * Trig=10、Echo=9（不反向測試，避免 GPIO 輸出與感測器 Echo 輸出互相對打）。
 * 印出 Echo 腳平常的電位、送出 Trig 後 40 ms 內 HIGH 的總時間。
 *   high_us ≈ 0          → 感測器沒回應（多半是 3.3V 推不動，或該方向接反）
 *   high_us 數百～數萬    → 有回應，cm ≈ high_us / 58
 *   idle=1 一直是 HIGH    → Echo 線接錯（可能接到電源）
 */

static void tryPins(int trig, int echo) {
  pinMode(trig, OUTPUT);
  pinMode(echo, INPUT);
  digitalWrite(trig, LOW);
  delay(5);
  int idle = digitalRead(echo);

  digitalWrite(trig, HIGH);
  delayMicroseconds(10);
  digitalWrite(trig, LOW);

  unsigned long t0 = micros(), highUs = 0, last = t0;
  int prev = digitalRead(echo);
  while (micros() - t0 < 40000UL) {
    unsigned long now = micros();
    int v = digitalRead(echo);
    if (prev == HIGH) highUs += now - last;
    prev = v;
    last = now;
  }
  Serial.print("trig=");   Serial.print(trig);
  Serial.print(" echo=");  Serial.print(echo);
  Serial.print("  idle="); Serial.print(idle);
  Serial.print("  high_us="); Serial.print((int)highUs);
  Serial.print("  cm~=");  Serial.println((int)(highUs / 58));
  pinMode(echo, INPUT);
  pinMode(trig, INPUT);   /* 兩支腳都放回輸入，避免互相對打 */
  delay(60);
}

void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("# HC-SR04 probe: wave your hand in front of the sensor");
}

void loop() {
  tryPins(10, 9);
  Serial.println("---");
  delay(1000);
}
