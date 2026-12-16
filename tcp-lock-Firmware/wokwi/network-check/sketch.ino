#include <WiFi.h>

constexpr char Host[] = "example.com";

void setup() {
  Serial.begin(115200);
  WiFi.onEvent([](WiFiEvent_t event) {
    if (event == ARDUINO_EVENT_WIFI_STA_CONNECTED) Serial.println("WIFI ASSOCIATED");
  });
  WiFi.mode(WIFI_STA);
  WiFi.begin("Wokwi-GUEST", "", 6);
  const auto started = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - started < 20000) delay(100);
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("DHCP TIMEOUT");
    return;
  }
  Serial.printf("DHCP OK ip=%s gateway=%s dns=%s\n", WiFi.localIP().toString().c_str(),
                WiFi.gatewayIP().toString().c_str(), WiFi.dnsIP().toString().c_str());

  IPAddress address;
  if (WiFi.hostByName(Host, address) != 1) {
    Serial.println("DNS FAILED");
    return;
  }
  Serial.printf("DNS OK %s = %s\n", Host, address.toString().c_str());

  WiFiClient client;
  if (!client.connect(address, 80, 6000)) {
    Serial.println("TCP FAILED");
    return;
  }
  Serial.println("TCP OK");
  client.print("GET / HTTP/1.1\r\nHost: example.com\r\nConnection: close\r\n\r\n");
  client.setTimeout(6000);
  const String status = client.readStringUntil('\n');
  if (status.startsWith("HTTP/")) Serial.printf("INTERNET OK %s\n", status.c_str());
  else Serial.println("HTTP RESPONSE MISSING");
  client.stop();
}

void loop() {
  delay(1000);
}
