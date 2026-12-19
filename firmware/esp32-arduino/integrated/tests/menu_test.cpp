#include <cassert>
#include <cstring>
#include <deque>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>
#include "../main/edge.cpp"

namespace fake {
struct Yield {};
struct Queue { unsigned capacity, size; std::deque<std::vector<unsigned char>> data; };
int64_t now = 1'000'000;
uint32_t cpu = 160;
bool fail_writes = false;
void (*worker)(void *) = nullptr;
std::function<void()> during_kdf;
std::map<std::string, unsigned> handles;
std::map<unsigned, std::map<std::string, std::string>> blobs;
std::map<unsigned, std::map<std::string, std::string>> pending;
std::optional<tcp_lock::integrated::EnrollmentJob> enrollment;
std::vector<tcp_lock::integrated::Intent> intents;
std::deque<tcp_lock::integrated::Completion> completions;
}
unsigned long millis() { return fake::now / 1000; }
void pinMode(byte, byte) {}
void digitalWrite(byte, int) {}
int digitalRead(byte) { return HIGH; }
int64_t esp_timer_get_time() { return fake::now; }
uint32_t getCpuFrequencyMhz() { return fake::cpu; }
bool setCpuFrequencyMhz(uint32_t mhz) { fake::cpu = mhz; return true; }
void esp_fill_random(void *p, size_t count) {
    static uint32_t seed = 73;
    auto out = static_cast<unsigned char *>(p);
    while (count--) { seed = seed * 1664525U + 1013904223U; *out++ = seed >> 24; }
}
QueueHandle_t xQueueCreate(unsigned count, unsigned size) { return new fake::Queue{count, size, {}}; }
int xQueueSend(QueueHandle_t handle, const void *data, unsigned) {
    auto &q = *static_cast<fake::Queue *>(handle);
    if (q.data.size() == q.capacity) return pdFALSE;
    auto p = static_cast<const unsigned char *>(data);
    q.data.emplace_back(p, p + q.size); return pdTRUE;
}
int xQueueReceive(QueueHandle_t handle, void *data, unsigned) {
    auto &q = *static_cast<fake::Queue *>(handle);
    if (q.data.empty()) return pdFALSE;
    std::memcpy(data, q.data.front().data(), q.size); q.data.pop_front(); return pdTRUE;
}
int xQueueReset(QueueHandle_t h) { static_cast<fake::Queue *>(h)->data.clear(); return pdPASS; }
int xTaskCreate(void (*fn)(void *), const char *, unsigned, void *, int, void *) { fake::worker = fn; return pdPASS; }
void vTaskDelay(unsigned ticks) {
    fake::now += ticks * 1000;
    if (ticks == 10) throw fake::Yield{};
    if (fake::during_kdf) { auto callback = std::move(fake::during_kdf); fake::during_kdf = {}; callback(); }
}
int nvs_flash_init_partition(const char *) { return ESP_OK; }
int nvs_open_from_partition(const char *partition, const char *name, int, nvs_handle_t *h) {
    auto [it, added] = fake::handles.emplace(std::string(partition) + '/' + name, fake::handles.size() + 1);
    (void)added; *h = it->second; return ESP_OK;
}
int nvs_open(const char *name, int mode, nvs_handle_t *h) { return nvs_open_from_partition("nvs", name, mode, h); }
int nvs_get_blob(nvs_handle_t h, const char *key, void *out, size_t *size) {
    auto it = fake::blobs[h].find(key);
    if (it == fake::blobs[h].end()) return ESP_ERR_NVS_NOT_FOUND;
    if (out) { assert(*size >= it->second.size()); std::memcpy(out, it->second.data(), it->second.size()); }
    *size = it->second.size(); return ESP_OK;
}
int nvs_set_blob(nvs_handle_t h, const char *key, const void *value, size_t size) {
    if (fake::fail_writes) return -2;
    fake::pending[h][key] = std::string(static_cast<const char *>(value), size); return ESP_OK;
}
int nvs_commit(nvs_handle_t h) {
    if (fake::fail_writes) return -2;
    for (const auto &[key, value] : fake::pending[h]) fake::blobs[h][key] = value;
    fake::pending[h].clear(); return ESP_OK;
}
namespace tcp_lock {
std::optional<std::string> canonical_unsigned(std::string_view body) {
    return body.size() <= wire_limit ? std::optional<std::string>{body} : std::nullopt;
}
namespace integrated {
void configure_operating(unsigned, unsigned) {}
bool edge_transport_live() { return true; }
bool next_scan(Scan &) { return false; }
bool next_completion(Completion &done) {
    if(fake::completions.empty()) return false;
    done=fake::completions.front(); fake::completions.pop_front(); return true;
}
unsigned fingerprint_capacity() { return 162; }
bool post_intent(const Intent &i) { fake::intents.push_back(i); return true; }
bool post_enrollment(const EnrollmentJob &j) { fake::enrollment = j; return true; }
}
}
namespace test {
using namespace tcp_lock::integrated;
using Tree = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
void pump() { try { fake::worker(nullptr); } catch (const fake::Yield &) {} }
void type(std::string_view keys) { for (char c : keys) { edge_key(c); pump(); } }
std::string lcd() { char a[17]{}, b[17]{}; edge_screen(a,b); return std::string(a) + '/' + b; }
Tree report() { const auto json = edge_report("{}"); return {cJSON_Parse(json.c_str()), cJSON_Delete}; }
cJSON *view(const Tree &tree) { return cJSON_GetObjectItemCaseSensitive(tree.get(), "edge"); }
cJSON *field(const cJSON *object, const char *key) { return cJSON_GetObjectItemCaseSensitive(object,key); }
int revision() { auto r=report(); return field(view(r),"revision")->valueint; }
void security_audit(const std::string &old_mode, bool old_dual, const std::string &new_mode, bool new_dual,
                    const char *source = "LOCAL_ADMIN", const std::string &command = "") {
    auto rows=field(logbook.get(),"rows"); cJSON *last=nullptr;
    for(auto row=rows->child; row; row=row->next)
        if(str(row,"reason")=="SECURITY") last=row;
    assert(last && str(last,"method")==source && num(last,"revision")==revision());
    auto before=field(last,"old"), after=field(last,"new");
    assert(str(before,"mode")==old_mode && cJSON_IsTrue(field(before,"dual"))==old_dual);
    assert(str(after,"mode")==new_mode && cJSON_IsTrue(field(after,"dual"))==new_dual);
    assert(!field(before,"pins") && !field(after,"pins"));
    if(!command.empty()) assert(str(last,"command_id")==command);
}
void menu() { type("*#123456#"); assert(lcd().find("1 User") != std::string::npos); }
void boot() {
    assert(start_edge()); edge_setup_button();
    type("C#123456#123456#23456789#23456789#");
    assert(revision()==1); assert(fake::cpu==160);
}
void all_menu() {
    menu(); type("1"); auto r=report(); assert(cJSON_GetArraySize(field(view(r),"people"))==1);
    menu(); type("2" "2#" "7#"); assert(fake::enrollment && fake::enrollment->slot==7);
    assert(complete_enrollment(*fake::enrollment,EnrollmentStage::stored)); fake::enrollment.reset();
    menu(); type("4" "2#" "0#"); r=report();
    assert(cJSON_IsFalse(field(cJSON_GetArrayItem(field(view(r),"people"),0),"active")));
    menu(); type("4" "2#" "1#");
    std::string previous_mode="NORMAL";
    for (const auto &[digit,expected] : std::vector<std::pair<std::string,std::string>>{{"1","ELEVATED"},{"2","LOCKDOWN"},{"0","NORMAL"}}) {
        menu(); type("5"); type(digit); assert(lcd().find(expected+"?")!=std::string::npos); type("#");
        r=report(); assert(expected==field(view(r),"mode")->valuestring);
        security_audit(previous_mode,false,expected,false); previous_mode=expected;
    }
    menu(); type("6" "1#"); r=report(); assert(cJSON_IsTrue(field(view(r),"dual")));
    security_audit("NORMAL",false,"NORMAL",true);
    menu(); type("6" "0#"); r=report(); assert(cJSON_IsFalse(field(view(r),"dual")));
    security_audit("NORMAL",true,"NORMAL",false);
    const std::vector<std::pair<std::string,int>> settings{{"1#10#",600},{"2#0#",0},{"3#30#",30},{"4#10#",10},{"5#60#",60}};
    const char *names[]{"door_open_alarm_seconds","failed_scan_lockout_threshold","failed_scan_cooldown_seconds","relock_if_not_open_seconds","dual_approval_window_seconds"};
    for(size_t i=0;i<settings.size();++i) {
        menu(); type("7"); type(settings[i].first); r=report(); auto value=field(field(view(r),"operating"),names[i]);
        assert(i==1 ? cJSON_IsNull(value) : value->valueint==settings[i].second);
    }
    menu(); type("9" "1"); assert(lcd().find("Bat web? #Luu")!=std::string::npos); type("#");
    assert(edge_pairing_enabled() && edge_provision_allowed());
    menu(); type("9" "0#"); assert(!edge_pairing_enabled());
    menu(); type("D"); assert(lcd().find("U2")!=std::string::npos); type("#"); assert(lcd().find("VT 7 U2")!=std::string::npos);
    menu(); type("A"); assert(lcd().find("Khong co canh")!=std::string::npos); type("*");
    menu(); type("3" "7#*"); r=report(); assert(cJSON_GetArraySize(field(view(r),"fingerprints"))==1);
    menu(); type("3" "7##"); assert(fake::enrollment && fake::enrollment->remove && fake::enrollment->slot==7);
    r=report(); assert(cJSON_GetArraySize(field(view(r),"fingerprints"))==0);
    assert(complete_enrollment(*fake::enrollment,EnrollmentStage::stored));
    const std::string command="3dfd1340-d4ad-4b6e-8d78-f7529722d2a5";
    auto change=parse(R"({"mode":"LOCKDOWN","dual":true})");
    assert(edit("SECURITY",change.get(),command).empty());
    security_audit("NORMAL",false,"LOCKDOWN",true,"WEB_ADMIN",command);
}
void shortcuts() {
    type("*A123456#" "11#"); assert(fake::enrollment && fake::enrollment->slot==11);
    assert(complete_enrollment(*fake::enrollment,EnrollmentStage::stored));
    type("*D123456#"); assert(lcd().find("U2")!=std::string::npos); type("#"); assert(lcd().find("VT 11 U2")!=std::string::npos);
    type("*B123456#" "11#*"); auto r=report(); assert(cJSON_GetArraySize(field(view(r),"fingerprints"))==1);
    type("*C123456#" "1#" "345678#345678#");
    type("*23456789#"); assert(!fake::intents.back().unlock);
    type("*345678#"); assert(fake::intents.back().unlock);
    // Numbered PIN menu and the separate current-admin proof.
    menu(); type("8" "2#" "123456#" "456789#456789#");
    type("*#123456#"); assert(lcd().find("Tu choi quan tri")!=std::string::npos);
    type("*#456789#"); assert(lcd().find("1 User")!=std::string::npos);
    type("*C456789#" "2#" "567890#567890#");
    type("*#567890#"); assert(lcd().find("1 User")!=std::string::npos);
}
void invalid_and_timeout() {
    menu(); type("9" "3#"); assert(lcd().find("Chon 0 hoac 1")!=std::string::npos);
    type("111#"); assert(edge_pairing_enabled()); // Selector replaces, never accumulates 111.
    menu(); type("7" "1#"); const int before=revision(); type("300#");
    assert(revision()==before && lcd().find("5..60 phut")!=std::string::npos);
    type("10#"); assert(revision()==before+1);
    menu(); type("7" "4#" "20#"); assert(lcd().find("5..15 giay")!=std::string::npos); type("*");
    type("234567890#"); assert(fake::intents.empty()); assert(lcd().find("Qua 8 chu so")!=std::string::npos);
    type("*23456789#"); assert(fake::intents.back().unlock);
    menu(); fake::now+=31'000'000; pump(); const int old=revision(); type("1#"); assert(revision()==old);
}
void queued_auth() {
    type("*#123456"); fake::during_kdf=[] { for(char c : std::string("91#")) edge_key(c); }; type("#");
    assert(edge_pairing_enabled());
    menu(); type("90#"); assert(!edge_pairing_enabled());
    type("*#000000"); fake::during_kdf=[] { for(char c : std::string("91#")) edge_key(c); }; type("#");
    assert(!edge_pairing_enabled());
    type("*#123456"); fake::during_kdf=[] { edge_key('*'); edge_key('9'); edge_key('1'); edge_key('#'); }; type("#");
    assert(!edge_pairing_enabled() && fake::cpu==160);
}
void storage_failure() {
    menu(); type("6" "1"); const int before=revision(); fake::fail_writes=true; type("#"); fake::fail_writes=false;
    auto r=report(); assert(!cJSON_IsTrue(field(view(r),"dual")) && revision()==before);
    assert(lcd().find("Tu choi")!=std::string::npos);
}
void alerts_and_conflicts() {
    type("*C123456#" "1#" "123456#123456#");
    assert(lcd().find("Tu choi")!=std::string::npos);
    type("*23456789#"); assert(fake::intents.back().unlock);
    for(int i=0;i<5;++i) type("*#000000#");
    auto r=report(); assert(cJSON_GetArraySize(field(view(r),"alerts"))==1);
    fake::now+=16'000'000; pump();
    menu(); type("A" "1#"); r=report(); assert(cJSON_GetArraySize(field(view(r),"alerts"))==0);
    type("*A123456#" "10#"); assert(fake::enrollment);
    assert(!complete_enrollment(*fake::enrollment,EnrollmentStage::unchanged,"DUPLICATE_FINGERPRINT"));
    r=report(); assert(cJSON_GetArraySize(field(view(r),"people"))==0);
}
void first_unlock_and_idle_status() {
    type("*A123456#" "11#"); assert(fake::enrollment);
    assert(complete_enrollment(*fake::enrollment,EnrollmentStage::stored)); type("*");
    fake::intents.clear();
    auto last=[] { auto rows=field(logbook.get(),"rows"); return cJSON_GetArrayItem(rows,cJSON_GetArraySize(rows)-1); };
    // Cold OPEN boot can have no attached PWM yet. Authorization must reach the
    // hardware worker, with no GRANTED recorded until its completion arrives.
    access(11,"","FINGERPRINT");
    assert(fake::intents.size()==1 && fake::intents.back().unlock && fake::intents.back().offline);
    assert(str(last(),"result")!="GRANTED");
    Completion done{}; auto intent=fake::intents.back();
    std::memcpy(done.id,intent.command_id,sizeof(done.id)); done.epoch=intent.epoch; done.executed=true;
    fake::completions.push_back(done); pump();
    assert(str(last(),"result")=="GRANTED" && num(last(),"slot")==11);
    access(11,"","FINGERPRINT"); intent=fake::intents.back();
    std::memcpy(done.id,intent.command_id,sizeof(done.id)); done.epoch=intent.epoch; done.executed=false;
    fake::completions.push_back(done); pump();
    assert(str(last(),"result")=="ERROR" && str(last(),"reason")=="DEVICE_ERROR");
    menu(); type("4" "2#" "0#"); fake::intents.clear();
    access(11,"","FINGERPRINT");
    assert(str(last(),"reason")=="USER_DISABLED");
    for(const auto &i:fake::intents) assert(!i.unlock);
    menu(); type("4" "2#" "1#"); menu(); type("6" "1#"); fake::intents.clear();
    access(11,"","FINGERPRINT"); assert(str(last(),"reason")=="SECOND_APPROVER_REQUIRED");
    for(const auto &i:fake::intents) assert(!i.unlock);
    menu(); type("5" "2#"); fake::intents.clear();
    access(11,"","FINGERPRINT"); assert(str(last(),"reason")=="LOCKDOWN_ACTIVE");
    for(const auto &i:fake::intents) assert(!i.unlock);
    close_menu(); display_until=0; put(logbook.get(),"loss",40);
    for(int second=0;second<30;++second) {
        fake::now+=1'000'000; char a[17]{},b[17]{};
        assert(!edge_screen(a,b));
    }
    auto public_state=report(); assert(num(view(public_state),"loss")==40);
}
}
int main(int argc, char **argv) {
    assert(argc==2); test::boot(); const std::string scenario=argv[1];
    if(scenario=="menus") test::all_menu();
    else if(scenario=="shortcuts") test::shortcuts();
    else if(scenario=="invalid") test::invalid_and_timeout();
    else if(scenario=="queue") test::queued_auth();
    else if(scenario=="storage") test::storage_failure();
    else if(scenario=="alerts") test::alerts_and_conflicts();
    else if(scenario=="access") test::first_unlock_and_idle_status();
    else assert(false);
    std::cout << "PASS actual C++ menu scenario: " << scenario << '\n';
}
