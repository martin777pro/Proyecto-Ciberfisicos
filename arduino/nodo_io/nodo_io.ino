// Nodo de E/S (Arduino Uno): mueve el servo, lee la perilla a 1 kHz y mide la temperatura del chip
// manual: el servo sigue a la perilla; automático: el ángulo lo manda la Pi
//
// I2C 0x08, lectura:   [pot_lo, pot_hi, theta_ref, seq]   (pot promedio x16)
//           escritura: [orden, a, b, control], control = 0x5A ^ orden ^ a ^ b
//             0x01 automático, a = ángulo
//             0x02 manual en el rango [a, b] (0, 0 deja el anterior)
//             0x03 a = 1 corta la señal del servo, a = 0 la devuelve (sola a los 30 s)
// SPI: llega [0xA1, 0, 0, 0, 0], responde [x, temp_hi, temp_lo, w_hi, w_lo]
//
// Ojo: la Pi es de 3,3 V, MISO va con divisor (docs/CONEXIONES.md)
#include <Wire.h>
#include <Servo.h>

const uint8_t I2C_ADDR = 0x08;
const uint8_t CMD_SET_REF = 0x01;
const uint8_t CMD_MANUAL = 0x02;
const uint8_t CMD_CORTE = 0x03;
const uint8_t SPI_CMD_NODE = 0xA1;
const uint8_t PIN_SERVO = 6;
const unsigned long TS_US = 1000;
const uint8_t WIN = 100;
const uint8_t WIN_TEMP = 20;          // cada 20 ventanas (2 s) se lee la temperatura
const uint8_t TEMP_SETTLE = 20;       // ms para que se estabilice la referencia de 1,1 V
const uint8_t BACK_SETTLE = 3;        // ms al volver a la referencia de 5 V
const uint8_t W_LAG = 10;             // la velocidad se mide como diferencia en 10 ms
uint8_t manMin = 60;                  // rango del servo en modo manual
uint8_t manMax = 120;
const uint8_t MAN_N = 20;             // la perilla se promedia en 20 ms
const uint8_t MAN_HIST = 2;           // el servo se mueve si la perilla pide 2 grados o más de cambio

const uint8_t MUX_POT = _BV(REFS0);                          // AVcc, canal 0
const uint8_t MUX_TEMP = _BV(REFS1) | _BV(REFS0) | _BV(MUX3);  // 1,1 V interna, canal 8

Servo servo;
volatile uint8_t thetaRef = 90;
volatile bool refChanged = true;
volatile bool manual = true;
volatile bool corte = false;          // true: el servo queda sin señal y no se mueve
volatile unsigned long corteMs = 0;
const unsigned long CORTE_MAX_MS = 30000;
uint16_t manAcc = 0;
uint8_t manN = 0;

volatile uint8_t i2cTx[4];
volatile uint16_t temp16 = 0, wMax = 0;
volatile uint8_t spiStep = 0;
volatile uint16_t spiTemp = 0, spiW = 0;
uint8_t seq = 0;

uint32_t potAcc = 0;
uint8_t nPot = 0, nWin = 0, winCount = 0;
uint16_t wWin = 0;
uint16_t ring[W_LAG];
uint8_t ringPos = 0, ringFill = 0;
uint8_t tempPhase = 0;                // 0 normal, >0 contando ms del cambio de referencia
unsigned long nextUs;

uint16_t adcRead(uint8_t mux) {
  ADMUX = mux;
  ADCSRA |= _BV(ADSC);
  while (ADCSRA & _BV(ADSC)) {}
  return ADCW;
}

// lectura completa de la temperatura con espera; solo se usa en setup()
uint16_t readTempBlocking() {
  adcRead(MUX_TEMP);
  delay(TEMP_SETTLE);
  uint16_t acc = 0;
  for (uint8_t i = 0; i < 4; i++) acc += adcRead(MUX_TEMP);
  adcRead(MUX_POT);
  delay(BACK_SETTLE);
  return acc * 4;                     // promedio de 4 por 16
}

void onI2CRequest() {
  Wire.write((const uint8_t *)i2cTx, 4);
}

void onI2CReceive(int n) {
  uint8_t m[4] = {0, 0, 0, 0};
  for (uint8_t i = 0; Wire.available(); i++) {
    uint8_t x = Wire.read();
    if (i < 4) m[i] = x;
  }
  if (n != 4 || m[3] != (0x5A ^ m[0] ^ m[1] ^ m[2])) return;
  if (m[0] == CMD_SET_REF) {
    thetaRef = m[1] > 180 ? 180 : m[1];
    manual = false;
    refChanged = true;
  } else if (m[0] == CMD_MANUAL) {
    if (m[1] > 0 && m[2] > m[1] && m[2] <= 180) {
      manMin = m[1];
      manMax = m[2];
    }
    manual = true;
  } else if (m[0] == CMD_CORTE) {
    corte = m[1] == 1;
    corteMs = millis();
  }
}

ISR(SPI_STC_vect) {
  uint8_t in = SPDR;
  if (in == SPI_CMD_NODE) {           // empieza una trama: se congela lo publicado
    spiTemp = temp16;
    spiW = wMax;
    SPDR = spiTemp >> 8;
    spiStep = 1;
  } else if (spiStep == 1) { SPDR = spiTemp & 0xFF; spiStep = 2; }
  else if (spiStep == 2)   { SPDR = spiW >> 8;      spiStep = 3; }
  else if (spiStep == 3)   { SPDR = spiW & 0xFF;    spiStep = 0; }
  else                     { SPDR = 0; }
}

void publishWindow() {
  uint16_t pot16 = nPot ? (uint16_t)((potAcc * 16UL) / nPot) : 0;
  seq++;
  noInterrupts();
  i2cTx[0] = pot16 & 0xFF;
  i2cTx[1] = pot16 >> 8;
  i2cTx[2] = thetaRef;
  i2cTx[3] = seq;
  wMax = wWin;
  interrupts();
  potAcc = 0;
  nPot = 0;
  wWin = 0;
}

void samplePot() {
  uint16_t p = adcRead(MUX_POT);
  potAcc += p;
  nPot++;
  if (ringFill >= W_LAG) {
    uint16_t old = ring[ringPos];
    uint16_t d = p > old ? p - old : old - p;
    if (d > wWin) wWin = d;
  } else {
    ringFill++;
  }
  ring[ringPos] = p;
  ringPos = (ringPos + 1) % W_LAG;
  if (manual) followKnob(p);
}

// promedio de 20 ms con histéresis, para que el servo no tiemble
void followKnob(uint16_t p) {
  manAcc += p;
  if (++manN < MAN_N) return;
  uint16_t avg = manAcc / MAN_N;
  manAcc = 0;
  manN = 0;
  uint8_t a = manMin + ((uint32_t)avg * (manMax - manMin) + 511) / 1023;
  uint8_t d = a > thetaRef ? a - thetaRef : thetaRef - a;
  if (d >= MAN_HIST || a == manMin || a == manMax) {
    if (a != thetaRef) {
      thetaRef = a;
      refChanged = true;
    }
  }
}

// fase de lectura de temperatura repartida en varios ms para no bloquear el muestreo
void stepTemp() {
  tempPhase++;
  if (tempPhase == 1) {
    adcRead(MUX_TEMP);
  } else if (tempPhase == TEMP_SETTLE) {
    uint16_t acc = 0;
    for (uint8_t i = 0; i < 4; i++) acc += adcRead(MUX_TEMP);
    noInterrupts();
    temp16 = acc * 4;
    interrupts();
    adcRead(MUX_POT);
  } else if (tempPhase >= TEMP_SETTLE + BACK_SETTLE) {
    tempPhase = 0;
    ringFill = 0;                     // no se calcula velocidad a través del hueco
  }
}

void setup() {
  servo.attach(PIN_SERVO, 500, 2400);   // 0,5 a 2,4 ms = 0 a 180 grados

  Wire.begin(I2C_ADDR);
  digitalWrite(SDA, LOW);               // sin pull-ups internas: el bus queda a 3,3 V por la Pi
  digitalWrite(SCL, LOW);
  Wire.onRequest(onI2CRequest);
  Wire.onReceive(onI2CReceive);

  pinMode(MISO, OUTPUT);                // SPI esclavo
  SPCR |= _BV(SPE) | _BV(SPIE);
  SPDR = 0;

  temp16 = readTempBlocking();
  nextUs = micros();
}

void loop() {
  noInterrupts();
  if (corte && millis() - corteMs > CORTE_MAX_MS) corte = false;
  interrupts();
  if (corte && servo.attached()) servo.detach();
  if (!corte && !servo.attached()) {
    servo.attach(PIN_SERVO, 500, 2400);
    refChanged = true;
  }
  if (refChanged && !corte) {
    refChanged = false;
    servo.write(thetaRef);
  }
  if ((long)(micros() - nextUs) < 0) return;
  nextUs += TS_US;

  if (tempPhase > 0) stepTemp();
  else samplePot();

  if (++nWin >= WIN) {
    publishWindow();
    nWin = 0;
    if (++winCount >= WIN_TEMP) {
      winCount = 0;
      tempPhase = 0;
      stepTemp();
    }
  }
}
