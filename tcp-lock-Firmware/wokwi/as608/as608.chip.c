#include "wokwi-api.h"
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>

enum { Capacity = 300, FrameSize = 64 };

typedef struct {
  uart_dev_t uart;
  uint32_t finger, fault;
  uint8_t templates[Capacity];
  uint8_t captured, first, second;
  bool merged, sending;
  uint8_t rx[FrameSize], tx[FrameSize];
  size_t used, expected;
} sensor_t;

static uint16_t word(const uint8_t* data) {
  return (data[0] << 8) | data[1];
}

static uint16_t checksum(const uint8_t* data, size_t end) {
  uint16_t sum = 0;
  for (size_t i = 6; i < end; ++i) sum += data[i];
  return sum;
}

static void process(sensor_t* s, const uint8_t* cmd, size_t size) {
  if (!size || s->sending || attr_read(s->fault) == 1) return;
  uint8_t* out = s->tx + 9;
  size_t length = 1;
  out[0] = 0;
  uint16_t slot;
  switch (cmd[0]) {
    case 0x0f:
      length = 17;
      for (size_t i = 1; i < length; ++i) out[i] = 0;
      out[5] = Capacity >> 8;
      out[6] = Capacity & 255;
      out[8] = 3;
      out[9] = out[10] = out[11] = out[12] = 0xff;
      out[16] = 6;
      break;
    case 0x01:
      s->captured = attr_read(s->finger);
      if (!s->captured) out[0] = 2;
      break;
    case 0x02:
      s->merged = false;
      if (size != 2 || !s->captured) out[0] = 7;
      else if (cmd[1] == 1) s->first = s->captured;
      else if (cmd[1] == 2) s->second = s->captured;
      else out[0] = 1;
      break;
    case 0x04:
      out[0] = 9;
      if (size != 6) { out[0] = 1; break; }
      {
        const uint8_t tmpl = (cmd[1] == 2) ? s->second : s->first;
        for (uint32_t i = word(cmd + 2), end = i + word(cmd + 4); i < end && i < Capacity; ++i) {
          if (tmpl && s->templates[i] == tmpl) {
            out[0] = 0;
            out[1] = i >> 8;
            out[2] = i;
            out[3] = 0;
            out[4] = 100;
            length = 5;
            break;
          }
        }
      }
      break;
    case 0x05:
      s->merged = s->first && s->first == s->second;
      if (!s->merged) out[0] = 0x0a;
      break;
    case 0x06:
      if (size != 4 || !s->merged) { out[0] = 1; break; }
      slot = word(cmd + 2);
      if (slot >= Capacity) out[0] = 0x0b;
      else s->templates[slot] = s->first;
      s->merged = false;
      break;
    case 0x0c:
      if (size != 5 || word(cmd + 3) != 1) { out[0] = 1; break; }
      slot = word(cmd + 1);
      if (slot >= Capacity) out[0] = 0x0b;
      else s->templates[slot] = 0;
      break;
    case 0x1f:
      if (size != 2) { out[0] = 1; break; }
      length = 33;
      for (size_t i = 1; i < length; ++i) out[i] = 0;
      for (unsigned i = 0, base = 256U * cmd[1]; i < 256 && base + i < Capacity; ++i)
        if (s->templates[base + i]) out[1 + i / 8] |= 1U << (i % 8);
      break;
    default:
      out[0] = 1;
  }
  const uint8_t hdr[] = {0xef, 1, 0xff, 0xff, 0xff, 0xff, 7, 0, length + 2};
  for (size_t i = 0; i < sizeof hdr; ++i) s->tx[i] = hdr[i];
  const uint16_t sum = checksum(s->tx, 9 + length);
  s->tx[9 + length] = sum >> 8;
  s->tx[10 + length] = sum ^ (attr_read(s->fault) == 2 ? 1 : 0);
  s->sending = true;
  if (!uart_write(s->uart, s->tx, 11 + length)) s->sending = false;
}

static void rx_byte(void* user, uint8_t byte) {
  sensor_t* s = user;
  if (!s->used && byte != 0xef) return;
  if (s->used >= FrameSize) {
    s->used = 0;
    return;
  }
  s->rx[s->used++] = byte;
  if (s->used == 9) {
    const uint16_t length = word(s->rx + 7);
    if (s->rx[1] != 1 || s->rx[6] != 1 || length < 3 || length > FrameSize - 9) {
      s->used = 0;
      return;
    }
    s->expected = 9 + length;
  }
  if (s->used >= 12 && s->used == s->expected) {
    const size_t end = s->used - 2;
    if (checksum(s->rx, end) == word(s->rx + end)) process(s, s->rx + 9, end - 9);
    s->used = 0;
  }
}

static void tx_done(void* user) { ((sensor_t*)user)->sending = false; }

void chip_init(void) {
  sensor_t* s = calloc(1, sizeof *s);
  if (!s) return;
  s->templates[12] = 1;
  s->templates[13] = 2;
  s->finger = attr_init("finger", 0);
  s->fault = attr_init("fault", 0);
  const uart_config_t cfg = {
    .rx = pin_init("RX", INPUT),
    .tx = pin_init("TX", OUTPUT_HIGH),
    .baud_rate = 57600,
    .rx_data = rx_byte,
    .write_done = tx_done,
    .user_data = s,
  };
  s->uart = uart_init(&cfg);
}
