#include "key_events.h"
#include <cassert>
#include <iostream>
#include <string>
#include <vector>
using namespace tcp_lock::integrated;
unsigned long clock_ms=0;
unsigned long millis() { return clock_ms; }
void pinMode(byte, byte) {}
void digitalWrite(byte, int) {}
int digitalRead(byte) { return HIGH; }
char labels[4][4]={{'1','2','3','A'},{'4','5','6','B'},{'7','8','9','C'},{'*','0','#','D'}};
byte rows[4]={10,11,12,13}, columns[4]={20,21,22,23};
class Matrix : public Keypad {
public:
    bool down[4][4]{};
    int column=-1;
    Matrix() : Keypad(makeKeymap(labels),rows,columns,4,4) {}
    void pin_mode(byte,byte) override {}
    void pin_write(byte pin,boolean value) override { if(value==LOW) column=pin-20; }
    int pin_read(byte pin) override { return down[pin-10][column] ? LOW : HIGH; }
};
int main() {
    // Demonstrate the pinned library's old API loses a new '#' behind held '1'.
    Matrix old;
    old.down[0][0]=true; clock_ms+=20; assert(old.getKey()=='1');
    old.down[3][2]=true; clock_ms+=20; assert(old.getKey()==NO_KEY);
    Matrix matrix; std::string received;
    const auto scan=[&](unsigned ms=20) { clock_ms+=ms; poll_pressed_keys(matrix,[&](char c){received+=c;}); };
    matrix.down[0][0]=true; scan(); assert(received=="1");
    matrix.down[3][2]=true; scan(); assert(received=="1#");
    scan(600); scan(600); assert(received=="1#"); // No repeats for HOLD.
    matrix.down[0][0]=matrix.down[3][2]=false; scan(); scan();
    matrix.down[3][2]=true; scan(); assert(received=="1##");
    matrix.down[3][2]=false; scan(); scan();
    // Every printed key label is reported once in a full matrix sweep.
    for(int r=0;r<4;++r) for(int c=0;c<4;++c) {
        received.clear(); matrix.down[r][c]=true; scan(); assert(received==std::string(1,labels[r][c]));
        matrix.down[r][c]=false; scan(); scan(); assert(received.size()==1);
    }
    std::cout << "PASS pinned keypad: overlapping digit/#, HOLD/release, all 16 labels\n";
}
