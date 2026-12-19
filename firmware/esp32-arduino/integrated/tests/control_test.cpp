#include "embedded.h"
#include <cassert>
#include <cstring>
#include <iostream>

using namespace tcp_lock::integrated;

int main() {
    DoorFsm door;
    door.open(100, false);
    assert(!door.should_lock(5099, false, 0));
    assert(door.should_lock(5100, false, 0));
    door.locked();
    door.open(0, false, 10000);
    assert(!door.should_lock(9999, false, 0));
    assert(!door.should_lock(10000, true, 10000));
    assert(!door.should_lock(86400000, true, 10000));
    assert(!door.should_lock(86401499, false, 86400000));
    assert(door.should_lock(86401500, false, 86400000));
    door.locked();
    door.open(0xfffffff0, false);
    assert(!door.should_lock(0x1000, false, 0));
    assert(door.should_lock(0x2000, false, 0));

    FingerRelease release;
    assert(!release.update(true, 0));
    assert(!release.update(true, 199));
    assert(release.update(true, 200));
    assert(!release.update(false, 201));
    assert(!release.update(true, 202));
    assert(release.update(true, 402));
    for(bool open : {false,true}) for(auto command : {
        std::optional<tcp_lock::ActuatorCommand>{},
        std::optional{tcp_lock::ActuatorCommand::locked},
        std::optional{tcp_lock::ActuatorCommand::unlocked}})
        for(bool sensor : {false,true}) for(bool pwm : {false,true}) {
            const auto screen=door_home_status(open,command,sensor,pwm);
            assert(std::strlen(screen.top)<=16 && std::strlen(screen.bottom)<=16);
            assert(std::strstr(screen.top,open?"CUA:MO":"CUA:DONG"));
            assert(std::strstr(screen.bottom,sensor?"VT:OK":"VT:LOI"));
            if(!command) assert(std::strstr(screen.top,"KH:?"));
            if(!command && !pwm) assert(std::strstr(screen.bottom,"SERVO:?"));
        }
    std::cout << "PASS door timing, OPEN guard, wraparound and finger release\n";
    std::cout << "PASS idle door/actuator/sensor status: 24 combinations, no invented position\n";
}
