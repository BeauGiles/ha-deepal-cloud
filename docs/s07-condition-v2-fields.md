# S07 `condition_v2` field inventory

Every field the 2.0 `getCarConditionByCarId` probe (`condition_v2` in Download diagnostics) returned on an Australian S07, beta32 download (2026-12-14). 451 fields across 9 service blocks, 103 populated in that one snapshot.

This is a **names-only** reference, like [sda-app-findings.md](sda-app-findings.md): no live values, because they are one car's telemetry at one moment. The decode work needs the values from a real download read against a known car state. The encodings match the **live MQTT** signals, not the REST poll (all 65 shared populated fields were identical in the beta32 snapshot), and a populated field is not always real: `environmentalTemp` sits at a constant `155` sentinel, not a usable outside temperature. See the `condition_v2` note in [diagnostics.md](diagnostics.md), and [Behaviour over time](#behaviour-over-time) for the fields with footnotes.

- **●** populated in the beta32 snapshot (had a value); blank means it came back empty then.
- **R** the same name already arrives in the live MQTT / raw signals the integration reads, so it is not new.

## `THU_Service` (THU服务[平台化])

18 fields, 8 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `SentryModePerHourMile` | 哨兵模式1小时消耗的里程 |  |  |
| `SentryModeSensitivity` | 哨兵模式灵敏度 |  |  |
| `carLocationLatitude` | 当前位置纬度 |  |  |
| `carLocationLongitude` | 当前位置经度 |  |  |
| `driverDoor` | 左前门状态 | ● | R |
| `driverDoorLock` | 左前门锁状态 | ● | R |
| `leftRearDoor` | 左后门状态 | ● | R |
| `leftRearDoorLock`[^sentinel] | 左后门锁状态 | ● | R |
| `parkingNumberData` | 车位号信息 |  |  |
| `parkingNumberTag` | 停车位号信息标志 |  |  |
| `passengerDoor` | 右前门状态 | ● | R |
| `passengerDoorLock` | 右前门锁状态 | ● | R |
| `rightRearDoor` | 右后门状态 | ● | R |
| `rightRearDoorLock`[^sentinel] | 右后门锁状态 | ● | R |
| `sentryModeActiveChangeTime2` | 哨兵模式激活状态改变时刻 |  |  |
| `sentryModeActiveRemainTime` | 哨兵模式剩余工作时间 |  |  |
| `sentryModeActiveSts` | 哨兵模式激活状态 |  |  |
| `sentryModeOnLength` | 哨兵模式开启时长 |  |  |

## `car_condition` (车况服务[平台化])

342 fields, 88 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `AC_RearDefrosterSwitch` | 后除霜状态 |  |  |
| `AirQualityInCarLevel` | 车内空气质量等级 |  |  |
| `BCUBattNumTot` | 可充电储能子系统数 |  |  |
| `BCUBattTraceCodeN` | 可充电储能系统编码 |  |  |
| `BcuBattTraceCodLen` | 可充电储能系统编码长度 |  |  |
| `ObcAcChrgMod` | 充电机交流充电模式 |  |  |
| `absoluteLoadValues` | 绝对负荷值 |  |  |
| `acChargeGunConnectionState` | 交流充电枪连接状态 | ● |  |
| `acReservationStatus` | 空调预约状态 |  |  |
| `accPedal` | 加速踏板位置 |  |  |
| `accel` | 加速度 |  |  |
| `airConditioningHairDirection`[^sentinel] | 空调吹风方向 | ● |  |
| `airConditioningHairRatings`[^varies] | 空调吹风等级 | ● |  |
| `airConditioningSetTemperature` | 空调设置温度值 | ● |  |
| `airConditioningSetTemperatures` | 空调设定温度 |  |  |
| `airConditioningSetTime`[^sentinel] | 空调设定时间 | ● |  |
| `airFlowRate` | 空气流量 |  |  |
| `airFuel` | 空燃比 |  |  |
| `airPurifierStatus` | 空气净化器状态 |  |  |
| `airRecycleStatus` | 空调内外循环状态 |  |  |
| `airStatus`[^static] | 空调状态 | ● |  |
| `alarmData` | 报警数据 |  |  |
| `alti` | 位置海拔 | ● | R |
| `atmosphericPressure` | 大气压力 |  |  |
| `averageEnergyConsumption` | 平均能耗（历史累积平均能耗） |  |  |
| `avgElePeriod` | 本期平均电耗 |  |  |
| `avgElePeriodFloat` | 本期平均电耗带小数 |  |  |
| `batteryChargeLightStatus` | 充电指示灯状态 |  |  |
| `batteryChargeStatus`[^static] | 电池充电状态 | ● |  |
| `batteryHeatingStatus` | 电池加热状态 |  |  |
| `batteryLowTemperatureHeater` | 电池低温加热器状态 |  |  |
| `batteryVoltage` | 蓄电池电压值 |  |  |
| `brakePedal` | 制动踏板状态(是否踏下) |  |  |
| `carMode` | 运行模式 |  |  |
| `carStatus` | 车辆状态 | ● | R |
| `caterpillaringFunction` | 蠕行功能状态 |  |  |
| `chargDeltMins` | 剩余充电时间 | ● |  |
| `chargeReservationStatus` | 充电预约状态 |  |  |
| `chargeSoc` | 充电百分比 | ● | R |
| `chargeStatus`[^twoenc] | 充电状态 | ● | R |
| `chargedElectronicLockStatus` | 充电电子锁状态 |  |  |
| `chargingCaseStatus` | 充电口盖状态 |  |  |
| `chargingGunConnectionState` | 充电枪连接状态 |  |  |
| `chargingPileStatus` | 充电机CP状态 |  |  |
| `chargingTimeExtensionReason` | 充电时间延长原因 |  |  |
| `clutchPedal` | 离合踏板状态 |  |  |
| `conditionidle` | 怠速状态 |  |  |
| `confTimeStamp` | 时间戳 |  |  |
| `connectStatus`[^static] | 车辆在线状态 | ● | R |
| `constantTempCabinStatus`[^static] | 恒温座舱状态 | ● | R |
| `crashlfo` | 碰撞输出信号 |  |  |
| `cruiseIndicate` | 巡航指示灯状态 |  |  |
| `dcDhargeGunConnectionState` | 直流充电枪连接状态 | ● |  |
| `dcStatus`[^static] | DCDC状态 | ● | R |
| `departTempStatus` | 离车温度保持状态反馈 |  |  |
| `diverWindow` | 左前窗状态 |  |  |
| `dkcBLEKeyPowerLowFlag` | 钥匙电量状态 |  |  |
| `driveMotorData` | 驱动电机数据 |  |  |
| `driverBuckleSwitch` | 主驾安全带状态 |  |  |
| `driverDoor` | 左前门状态 | ● | R |
| `driverDoorLock` | 左前门锁状态 | ● | R |
| `driverSeatAirStatus`[^seat] | 主驾座椅通风状态 | ● | R |
| `driverSeatHeatStatus`[^seat] | 主驾座椅加热状态 | ● | R |
| `driverWarningLamp` | 主驾SRS警告灯状态（安全气囊） |  |  |
| `driverWindowStatus` | 主驾车窗状态 |  |  |
| `dtcClearMileage` | 自故障码清除后的行驶里程 |  |  |
| `dvdStatus` | DVD车机状态 |  |  |
| `energyRecoveryStatus` | 能量回收状态 |  |  |
| `energytrunk` | 电动行李箱状态 | ● | R |
| `engineSpeed` | 发动机转速 |  |  |
| `engineStartHibit` | 发动机启动禁止状态 |  |  |
| `engineStatus` | 发动机工作状态 |  |  |
| `engineTrunkStatus` | 前舱盖状态 |  |  |
| `engineType` | 发动机类型 |  |  |
| `engineWaterTemp` | 发动机冷却液温度 |  |  |
| `environmentalTemp`[^sentinel] | 车外温度 | ● |  |
| `environmentalTempFloat` | 车外温度带小数 |  |  |
| `etcStatus` | ETC状态 |  |  |
| `floatTemperature` | 带小数的空调温度-空调设定温度 |  |  |
| `flushEvaporationControlInstruction` | 蒸发冲洗控制指令 |  |  |
| `frWindowStatus` | 副驾车窗状态 |  |  |
| `frontDefrostStatus`[^static] | 前除霜状态 | ● |  |
| `frontDefrosterSwitch`[^static] | 前除霜信号 | ● |  |
| `frontFoglamp` | 前雾灯工作状态 | ● | R |
| `frontGlassHeadStaus` | 前挡风玻璃加热状态 |  |  |
| `frontReqWindLevel` | 前排风量调节 | ● |  |
| `fuel` | 长时燃油修正值 |  |  |
| `fuelConsumption100km` | 100KM油耗 |  |  |
| `fuelConsumptionMs` | 百毫秒油耗 |  |  |
| `fuelLeftover` | 剩余油量，单位：L，整数 |  |  |
| `fulePressureLowFlag` | 16031 |  |  |
| `gearBrakeForce` | 档位制动力状态 |  |  |
| `gearDriveForce` | 档位驱动力状态 |  |  |
| `gpsTime` | 位置时间 | ● | R |
| `handlebrakeStatus` | 手刹状态 |  |  |
| `heading` | 方位角度值 | ● | R |
| `highBeam` | 远光灯工作状态 | ● | R |
| `hood` | 发动机舱盖状态 | ● | R |
| `hrottleValvePositionError` | 节气门位置故障 |  |  |
| `igniteCumulativeMileage` | 行程开始的累积里程 |  |  |
| `igniteCumulativeOil` | 行程开始的累积耗油 |  |  |
| `ignitionAdvance` | 第一缸点火提前角 |  |  |
| `ignitionTime` | 行程开始时间 |  |  |
| `inAirTemperature` | 进气温度 |  |  |
| `innerHumidity` | 车端湿度 | ● |  |
| `insulateResistance` | 绝缘电阻 | ● | R |
| `isRealtime` | 是否为实时数据 |  |  |
| `keyAlarm` | 警戒状态信息 |  |  |
| `keyInSignal` | 钥匙未拔状态 |  |  |
| `keyLowPower` | 钥匙低电量 |  |  |
| `keylessDriveStatus` | 无钥匙驾驶状态TLV |  |  |
| `keylessDrivingUseFeedback` | 无钥匙驾驶使用反馈提示信号 |  |  |
| `lat` | 位置纬度 | ● | R |
| `leaveMaintainDay` | 剩余保养时间 |  |  |
| `leftAnteriorWindowDegree` | 左前窗开启程度 | ● | R |
| `leftBackSeatHeatStatus` | 左后驾座椅加热状态 |  |  |
| `leftBackSeatVentilateStatus` | 左后驾座椅通风状态 |  |  |
| `leftFrontTireTemperature` | 左前胎温度 |  |  |
| `leftRearDoor` | 左后门状态 | ● | R |
| `leftRearDoorLock`[^sentinel] | 左后门锁状态 | ● | R |
| `leftRearTireTemperature` | 右前胎温度 |  |  |
| `leftRearWarningLamp` | 左侧SRS警告灯状态（安全气囊） |  |  |
| `leftRearWindow` | 左后窗状态 |  |  |
| `leftRearWindowDegree` | 左后窗开启程度 | ● | R |
| `lfPressureWarning` | 左前胎胎压状态 | ● | R |
| `lfTyrePressure` | 左前胎胎压 | ● | R |
| `lng` | 位置经度 | ● | R |
| `locationSwitch` | 位置查询开关设置项 | ● | R |
| `longEleConsymp` | 长期平均电耗 |  |  |
| `longEleConsympFloat` | 长期平均电耗带小数 |  |  |
| `lowBeam` | 近光灯工作状态 | ● | R |
| `lowOilPressureFlag` | 机油压力过低标志位 |  |  |
| `lrPressureWarning` | 左后胎胎压状态 | ● | R |
| `lrTyrePressure` | 左后胎胎压 | ● | R |
| `maintainMileageRemaind` | 剩余保养里程 |  |  |
| `maxMinValue` | 极值数据 |  |  |
| `maxSpeedOfTheEngineIgnition` | 发动机自点火后最高转速 |  |  |
| `milLamp` | MIL指示灯状态（故障指示灯） |  |  |
| `mileageInformation` | 电池剩余电量可行驶里程 |  |  |
| `networkType` | 网络类型 |  |  |
| `nevChargeSystemTemperatureDtoList` | 可充电储能装置温度数据 |  |  |
| `nevChargeSystemVoltageDtoList` | 可充电储能装置电压数据 |  |  |
| `obcChrgInpAcI` | 充电机交流端实时输入电流 | ● |  |
| `obcChrgInpAcIL2` | 充电机交流L2端实时输入电流 |  |  |
| `obcChrgInpAcIL3` | 充电机交流L3端实时输入电流 |  |  |
| `obcChrgInpAcU` | 充电机交流端实时输入电压 |  |  |
| `obcChrgInpAcUL2` | 充电机交流L2端实时输入电压 |  |  |
| `obcChrgInpAcUL3` | 充电机交流L3端实时输入电压 |  |  |
| `orderEndTime` | 预约结束时间 |  |  |
| `orderStartTime` | 预约开始时间 |  |  |
| `outPm25` | 车外PM2.5 |  |  |
| `oxygenSensorLocation` | 氧传感器位置 |  |  |
| `passengerBuckleSwitch` | 副驾安全带状态 |  |  |
| `passengerDoor` | 右前门状态 | ● | R |
| `passengerDoorLock` | 右前门锁状态 | ● | R |
| `passengerSeatAirStatus`[^seat] | 副驾座椅通风状态 | ● | R |
| `passengerSeatHeatStatus`[^seat] | 副驾座椅加热状态 | ● | R |
| `passengerWarningLamp` | 副驾SRS警告灯状态（安全气囊） |  |  |
| `passengerWindow` | 右前窗状态 |  |  |
| `pm25` | 车内PM2.5 |  |  |
| `positionLamp` | 位置灯工作状态 | ● | R |
| `powerBatteryBreakStatus` | 动力电池保温状态 |  |  |
| `powerLineStatus` | 充电线缆连接状态 |  |  |
| `powerSaveActiveStatus` | 省电模式激活状态 |  |  |
| `powerSaveSwitchStatus` | 省电模式开关状态 |  |  |
| `powerStatusFeedBack` | 电源状态反馈 | ● | R |
| `pressure` | 进气歧管压力 |  | R |
| `ptsGateStatus` | 后背门工作状态 |  |  |
| `quickDownTempstatus` | 急速降温状态 |  |  |
| `quickUpTempstatus` | 急速升温状态 |  |  |
| `rearFoglamp` | 后雾灯工作状态 | ● | R |
| `remainPower` | 当前电量 |  |  |
| `remainedOilMile` | 剩余油量可行驶里程 |  |  |
| `remainedPowerMile` | 剩余电量续航里程 | ● | R |
| `remainingFuel` | 剩余油量百分比 |  |  |
| `reservationBatteryHeatingStatus` | 预约电池加热状态 |  |  |
| `reservePlan` | 是否有预约计划 |  |  |
| `rfPressureWarning` | 右前胎胎压状态 | ● | R |
| `rfTyrePressure` | 右前胎胎压 | ● | R |
| `rightAnteriorWindowDegree` | 右前窗开启程度 | ● | R |
| `rightBackSeatHeatStatus` | 右后驾座椅加热状态 |  |  |
| `rightBackSeatVentilateStatus` | 右后驾座椅通风状态 |  |  |
| `rightFrontTireTemperature` | 左后胎温度 |  |  |
| `rightRearDoor` | 右后门状态 | ● | R |
| `rightRearDoorLock`[^sentinel] | 右后门锁状态 | ● | R |
| `rightRearTireTemperature` | 右后胎温度 |  |  |
| `rightRearWarningLamp` | 右侧SRS警告灯状态（安全气囊） |  |  |
| `rightRearWindow` | 右后窗状态 |  |  |
| `rightRearWindowDegree` | 右后窗开启程度 | ● | R |
| `rlWindowStatus` | 左后车窗状态 |  |  |
| `rrPressureWarning` | 右后胎胎压状态 | ● | R |
| `rrTyrePressure` | 右后胎胎压 | ● | R |
| `rrWindowStatus` | 右后车窗状态 |  |  |
| `sasSensorFalure` | 角度传感器失效 |  |  |
| `satNum` | 有效卫星数 | ● | R |
| `shiftPosition` | 换挡器位置 |  |  |
| `shiftPositionStatus` | 换挡器位置状态 |  |  |
| `shortTermFuelTrim` | 短时燃油修正值 |  |  |
| `signaIntensity` | 信号强度 |  |  |
| `sinceTheEngineStartTime` | 自发动机启动时间 |  |  |
| `skyWindowDegree` | 天窗开启程度 |  |  |
| `soc` | SOC | ● | R |
| `socDsp` | 动力电池显示SOC | ● |  |
| `spoilerMovement` | 电动尾翼运动状态 |  |  |
| `spoilerPosition` | 电动尾翼位置 |  |  |
| `ssmWarningLampCtrol` | 起停系统警告灯控制 |  |  |
| `steeringWheelHeating` | 方向盘加热关闭状态 | ● | R |
| `steeringWheelHeatingLevel` | 方向盘加热档位 |  |  |
| `storageBatteryTemperature` | 蓄电池温度 |  |  |
| `sunroof` | 天窗状态 |  |  |
| `sunroofPOSDirection` | 天窗运行区间 |  |  |
| `sunroofPOSVIT` | 天窗开度反馈 |  |  |
| `svsLamp` | SVS指示灯状态 |  |  |
| `symbolRrrorRate` | 误码率 |  |  |
| `throttleActuatorControlInstruction` | 节气门执行控制指令 |  |  |
| `throttleValve` | 相对节气门位置 |  |  |
| `totalCurrent` | 总电流 | ● |  |
| `totalOdometer` | 总里程 | ● | R |
| `totalResidualMileage` | 剩余电量和油量可行驶总里程 |  |  |
| `totalVoltage` | 总电压 | ● | R |
| `trackEndTime` | 行程结束时间 |  |  |
| `trackFuelConsumption100km` | 单次行程的平均油耗 |  |  |
| `trackStatus` | 行程状态标志 |  |  |
| `tripConsumptionPower ` | 行程小计电量 |  |  |
| `trunk`[^twoenc] | 行李箱门状态 | ● | R |
| `turnLndicatorLeft` | 左转向灯信号状态 | ● | R |
| `turnLndicatorRight` | 右转向灯信号状态 | ● | R |
| `unlockKeyDrivingStartTime` | 无钥匙驾驶开始时间 |  |  |
| `unlockKeyDrivingStatus` | 无钥匙驾驶状态 |  |  |
| `vcuGearPson` | 整车实际挡位 |  |  |
| `vehicleSpeed` | 车速 | ● | R |
| `vehicleTemperature` | 车内温度 | ● |  |
| `vehicleTemperatureFloat` | 车内温度带小数 |  |  |
| `SentryModePerHourMile` | 哨兵模式1小时消耗的里程 |  |  |
| `SentryModeSensitivity` | 哨兵模式灵敏度 |  |  |
| `carLocationLatitude` | 当前位置纬度 |  |  |
| `carLocationLongitude` | 当前位置经度 |  |  |
| `driverDoor` | 左前门状态 | ● | R |
| `driverDoorLock` | 左前门锁状态 | ● | R |
| `leftRearDoor` | 左后门状态 | ● | R |
| `leftRearDoorLock`[^sentinel] | 左后门锁状态 | ● | R |
| `parkingNumberData` | 车位号信息 |  |  |
| `parkingNumberTag` | 停车位号信息标志 |  |  |
| `passengerDoor` | 右前门状态 | ● | R |
| `passengerDoorLock` | 右前门锁状态 | ● | R |
| `rightRearDoor` | 右后门状态 | ● | R |
| `rightRearDoorLock`[^sentinel] | 右后门锁状态 | ● | R |
| `sentryModeActiveChangeTime2` | 哨兵模式激活状态改变时刻 |  |  |
| `sentryModeActiveRemainTime` | 哨兵模式剩余工作时间 |  |  |
| `sentryModeActiveSts` | 哨兵模式激活状态 |  |  |
| `sentryModeOnLength` | 哨兵模式开启时长 |  |  |
| `driverSeatAirStatus`[^seat] | 主驾座椅通风状态 | ● | R |
| `driverSeatHeatStatus`[^seat] | 主驾座椅加热状态 | ● | R |
| `hoodStatus` | 发动机舱盖状态 |  |  |
| `leftBackSeatHeatStatus` | 左后驾座椅加热状态 |  |  |
| `leftBackSeatVentilateStatus` | 左后驾座椅通风状态 |  |  |
| `passengerSeatAirStatus`[^seat] | 副驾座椅通风状态 | ● | R |
| `passengerSeatHeatStatus`[^seat] | 副驾座椅加热状态 | ● | R |
| `rightBackSeatHeatStatus` | 右后驾座椅加热状态 |  |  |
| `rightBackSeatVentilateStatus` | 右后驾座椅通风状态 |  |  |
| `sunroofStatus` | 天窗状态 |  |  |
| `trunkStatus` | 行李箱门状态 |  |  |
| `acChrgLockSts` | 交流枪电子锁状态 |  |  |
| `chargeCoverStatus` | 充电盖板状态 |  |  |
| `BattACChrgInCurr` | 电池充电电流（交流） |  |  |
| `BattDCChrgInCurr` | 电池充电电流（直流） |  |  |
| `ChrgSts` | 电池充电状态 |  |  |
| `SOCDsp` | 剩余表显电量 |  |  |
| `acPowerExternalVal` | 外接充电功率 |  |  |
| `battACChrgInCurr`[^static] | 电池充电电流（交流）-b | ● |  |
| `battDCChrgInCurr`[^packcurrent] | 电池充电电流（直流）-b | ● |  |
| `bookingChrgStartReqTime` | 预计开始充电时间 |  |  |
| `chargDeltMins` | 剩余充电时间 | ● |  |
| `chargeCurrentVal` | 充电电流 |  |  |
| `chargeVoltageVal` | 充电电压 |  |  |
| `chargedElectronicLockStatus` | 电子锁状态 |  |  |
| `confTimeStamp` | 预约时间戳 |  |  |
| `dcChargeGunConnectionState` | 直流枪状态 |  |  |
| `logoutTime` | 登出时间 |  |  |
| `logout_SN` | 登出流水号 |  |  |
| `BCUBattNumTot` | 可充电储能子系统数 |  |  |
| `BCUBattTraceCodeN` | 可充电储能系统编码 |  |  |
| `BcuBattTraceCodLen` | 可充电储能系统编码长度 |  |  |
| `iccid` | ICCID |  |  |
| `loginSN` | 登入流水号 |  |  |
| `loginTime` | 登入时间 |  |  |
| `fragranceAwayOne` | 通道1香氛香型 |  |  |
| `fragranceAwayThree` | 通道3香氛香型 |  |  |
| `fragranceAwayTwo` | 通道2香氛香型 |  |  |
| `fragranceConcentration` | 香氛浓度 |  |  |
| `fragranceOpenOrClose` | 香氛状态 |  |  |
| `fragranceStateThree` | 通道3香氛余量状态 |  |  |
| `fragranceStateTwo` | 通道2香氛余量状态 |  |  |
| `ragranceStateOne` | 通道1香氛余量状态 |  |  |
| `absLightStatus` | 制动防抱死系统ABS故障 |  |  |
| `absStatus` | ABS防抱死系统故障 |  |  |
| `accLightStatus` | 自适应巡航系统故障 |  |  |
| `accStatus` | ACC（自适应巡航）异常 |  |  |
| `aebLightStatus` | AEB故障 |  |  |
| `airBagLightStatus` | 安全气囊故障 |  |  |
| `airbagSystemStatus` | 安全气囊系统故障 |  |  |
| `assistantSteeringStatus` | 助力转向系统故障 |  |  |
| `batt12VLightStatus` | 12V蓄电池故障 |  |  |
| `batteryPowerSystemStatus` | 电池动力系统异常 |  |  |
| `batteryVoltageError` | 蓄电池电压故障检测 |  |  |
| `bcmStatus` | BCM（车身）异常 |  |  |
| `bcuBattSocLightStatus` | 低电荷状态报警 |  |  |
| `brakeFluidLightStatus` | 制动液位低报警 |  |  |
| `brakeFluidStatus` | 制动液不足提醒 |  |  |
| `brakeLightStatus` | 制动系统故障 |  |  |
| `chargeSystemStatus` | 充电系统故障 |  |  |
| `coolanTemperatureLightStatus` | 水温过高报警 |  |  |
| `electronicControlSystemStatus` | 电控系统故障 |  |  |
| `electronichandbrakeStatus` | 电子手刹故障 |  |  |
| `emsLightStatus` | 发动机故障报警 |  |  |
| `engineCoolantStatus` | 发动机冷却液温度异常 |  |  |
| `engineSystemStatus` | 发动机系统故障 |  |  |
| `epbLightStatus` | EPB故障 |  |  |
| `epsLightStatus` | EPS故障 |  |  |
| `espLightStatus` | 电子稳定性控制系统故障 |  |  |
| `evpowercontrolSystemStatus` | 新能源动力控制系统 |  |  |
| `iaccLightStatus` | 集成式自适应巡航系统故障 |  |  |
| `keylessEntryStartSystemStatus` | 无钥匙进入启动系统 |  |  |
| `lcdalStatus` | LCDAL异常（左侧并线辅助） |  |  |
| `lcdarStatus` | LCDAR（右侧并线辅助）异常 |  |  |
| `ldwStatus` | LDW（车道偏离）异常 |  |  |
| `lwdLightStatus` | 车道辅助系统故障 |  |  |
| `machineOilStatus` | 机油不足提醒 |  |  |
| `motorSystemStatus` | 电机系统故障 |  |  |
| `oilFuelLightStatus` | 低油量报警 |  |  |
| `oilPressureLightStatus` | 机油压力低 |  |  |
| `pepsLightStatus` | 无钥匙进入启动系统故障 |  |  |
| `powerBatteryStatus` | 动力电池故障 |  |  |
| `powerBatteryTemperatureStatus` | 动力电池温度异常 |  |  |
| `powerBatteryVoltageStatus` | 动力电池电压异常 |  |  |
| `powerLimitLightStatus` | 驱动功率限制报警 |  |  |
| `powerSystemLightStatus` | 系统故障 |  |  |
| `reverseRadarStatus` | 倒车雷达故障 |  |  |
| `tireTemperatureStatus` | 胎温异常 |  |  |
| `tpmsLightStatus` | 胎压故障告警 |  |  |
| `transmissionSystemStatus` | 变速器系统故障 |  |  |
| `vehicleStabilityControlSystemStatus` | 车身稳定控制系统故障 |  |  |

## `BDC_Service` (车身控制器服务[平台化])

11 fields, 4 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `driverSeatAirStatus`[^seat] | 主驾座椅通风状态 | ● | R |
| `driverSeatHeatStatus`[^seat] | 主驾座椅加热状态 | ● | R |
| `hoodStatus` | 发动机舱盖状态 |  |  |
| `leftBackSeatHeatStatus` | 左后驾座椅加热状态 |  |  |
| `leftBackSeatVentilateStatus` | 左后驾座椅通风状态 |  |  |
| `passengerSeatAirStatus`[^seat] | 副驾座椅通风状态 | ● | R |
| `passengerSeatHeatStatus`[^seat] | 副驾座椅加热状态 | ● | R |
| `rightBackSeatHeatStatus` | 右后驾座椅加热状态 |  |  |
| `rightBackSeatVentilateStatus` | 右后驾座椅通风状态 |  |  |
| `sunroofStatus` | 天窗状态 |  |  |
| `trunkStatus` | 行李箱门状态 |  |  |

## `OBC_Service` (车载充电机服务[平台化])

2 fields, 0 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `acChrgLockSts` | 交流枪电子锁状态 |  |  |
| `chargeCoverStatus` | 充电盖板状态 |  |  |

## `BMS_Service` (电池管理服务[平台化)

14 fields, 3 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `BattACChrgInCurr` | 电池充电电流（交流） |  |  |
| `BattDCChrgInCurr` | 电池充电电流（直流） |  |  |
| `ChrgSts` | 电池充电状态 |  |  |
| `SOCDsp` | 剩余表显电量 |  |  |
| `acPowerExternalVal` | 外接充电功率 |  |  |
| `battACChrgInCurr`[^static] | 电池充电电流（交流）-b | ● |  |
| `battDCChrgInCurr`[^packcurrent] | 电池充电电流（直流）-b | ● |  |
| `bookingChrgStartReqTime` | 预计开始充电时间 |  |  |
| `chargDeltMins` | 剩余充电时间 | ● |  |
| `chargeCurrentVal` | 充电电流 |  |  |
| `chargeVoltageVal` | 充电电压 |  |  |
| `chargedElectronicLockStatus` | 电子锁状态 |  |  |
| `confTimeStamp` | 预约时间戳 |  |  |
| `dcChargeGunConnectionState` | 直流枪状态 |  |  |

## `GB_Logout_Service` (国标登出服务[平台化])

2 fields, 0 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `logoutTime` | 登出时间 |  |  |
| `logout_SN` | 登出流水号 |  |  |

## `GB_Login_Service` (国标登入服务[平台化])

6 fields, 0 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `BCUBattNumTot` | 可充电储能子系统数 |  |  |
| `BCUBattTraceCodeN` | 可充电储能系统编码 |  |  |
| `BcuBattTraceCodLen` | 可充电储能系统编码长度 |  |  |
| `iccid` | ICCID |  |  |
| `loginSN` | 登入流水号 |  |  |
| `loginTime` | 登入时间 |  |  |

## `AC_Service` (空调系统服务[平台化])

8 fields, 0 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `fragranceAwayOne` | 通道1香氛香型 |  |  |
| `fragranceAwayThree` | 通道3香氛香型 |  |  |
| `fragranceAwayTwo` | 通道2香氛香型 |  |  |
| `fragranceConcentration` | 香氛浓度 |  |  |
| `fragranceOpenOrClose` | 香氛状态 |  |  |
| `fragranceStateThree` | 通道3香氛余量状态 |  |  |
| `fragranceStateTwo` | 通道2香氛余量状态 |  |  |
| `ragranceStateOne` | 通道1香氛余量状态 |  |  |

## `troubleDiagonotics` (诊断服务[平台化])

48 fields, 0 populated.

| Field | Name | Pop. | In raw |
| --- | --- | :---: | :---: |
| `absLightStatus` | 制动防抱死系统ABS故障 |  |  |
| `absStatus` | ABS防抱死系统故障 |  |  |
| `accLightStatus` | 自适应巡航系统故障 |  |  |
| `accStatus` | ACC（自适应巡航）异常 |  |  |
| `aebLightStatus` | AEB故障 |  |  |
| `airBagLightStatus` | 安全气囊故障 |  |  |
| `airbagSystemStatus` | 安全气囊系统故障 |  |  |
| `assistantSteeringStatus` | 助力转向系统故障 |  |  |
| `batt12VLightStatus` | 12V蓄电池故障 |  |  |
| `batteryPowerSystemStatus` | 电池动力系统异常 |  |  |
| `batteryVoltageError` | 蓄电池电压故障检测 |  |  |
| `bcmStatus` | BCM（车身）异常 |  |  |
| `bcuBattSocLightStatus` | 低电荷状态报警 |  |  |
| `brakeFluidLightStatus` | 制动液位低报警 |  |  |
| `brakeFluidStatus` | 制动液不足提醒 |  |  |
| `brakeLightStatus` | 制动系统故障 |  |  |
| `chargeSystemStatus` | 充电系统故障 |  |  |
| `coolanTemperatureLightStatus` | 水温过高报警 |  |  |
| `electronicControlSystemStatus` | 电控系统故障 |  |  |
| `electronichandbrakeStatus` | 电子手刹故障 |  |  |
| `emsLightStatus` | 发动机故障报警 |  |  |
| `engineCoolantStatus` | 发动机冷却液温度异常 |  |  |
| `engineSystemStatus` | 发动机系统故障 |  |  |
| `epbLightStatus` | EPB故障 |  |  |
| `epsLightStatus` | EPS故障 |  |  |
| `espLightStatus` | 电子稳定性控制系统故障 |  |  |
| `evpowercontrolSystemStatus` | 新能源动力控制系统 |  |  |
| `iaccLightStatus` | 集成式自适应巡航系统故障 |  |  |
| `keylessEntryStartSystemStatus` | 无钥匙进入启动系统 |  |  |
| `lcdalStatus` | LCDAL异常（左侧并线辅助） |  |  |
| `lcdarStatus` | LCDAR（右侧并线辅助）异常 |  |  |
| `ldwStatus` | LDW（车道偏离）异常 |  |  |
| `lwdLightStatus` | 车道辅助系统故障 |  |  |
| `machineOilStatus` | 机油不足提醒 |  |  |
| `motorSystemStatus` | 电机系统故障 |  |  |
| `oilFuelLightStatus` | 低油量报警 |  |  |
| `oilPressureLightStatus` | 机油压力低 |  |  |
| `pepsLightStatus` | 无钥匙进入启动系统故障 |  |  |
| `powerBatteryStatus` | 动力电池故障 |  |  |
| `powerBatteryTemperatureStatus` | 动力电池温度异常 |  |  |
| `powerBatteryVoltageStatus` | 动力电池电压异常 |  |  |
| `powerLimitLightStatus` | 驱动功率限制报警 |  |  |
| `powerSystemLightStatus` | 系统故障 |  |  |
| `reverseRadarStatus` | 倒车雷达故障 |  |  |
| `tireTemperatureStatus` | 胎温异常 |  |  |
| `tpmsLightStatus` | 胎压故障告警 |  |  |
| `transmissionSystemStatus` | 变速器系统故障 |  |  |
| `vehicleStabilityControlSystemStatus` | 车身稳定控制系统故障 |  |  |

## Behaviour over time

The footnoted fields above were watched across one hour of live MQTT pushes (every 30 seconds) plus the REST polls in a 0.5.1-beta6 download from the same AU S07 (2026-12-16, 06:03 to 07:06 UTC). The car was driven for about the first 10 minutes, then parked. It was not AC charging and the A/C and defrost were not used, so a field that held one value may still move when those are on. A capture with the climate running is the next step for those.

[^sentinel]: Held one value for the whole hour, and the value is the maximum for its bit width or an out-of-range number: `environmentalTemp` 155, `airConditioningHairDirection` 15 (4-bit max), `airConditioningSetTime` 31 (5-bit max), `leftRearDoorLock` and `rightRearDoorLock` 3 (2-bit max). Treat these as "not available" sentinels. They are not worth mapping to entities.

[^static]: Held one value for the whole hour (`airStatus` 1, `frontDefrostStatus` 1, `frontDefrosterSwitch` 0, `dcStatus` 1, `connectStatus` 1, `batteryChargeStatus` 0, `constantTempCabinStatus` 0, `battACChrgInCurr` 0.0). The value is in range, so the field may be real but idle in this capture (no A/C, defrost or AC charging). Unconfirmed until a capture with the feature in use shows it change.

[^packcurrent]: Changed constantly: -74.1 to +85.9 A while driving, settling at 2.2 to 2.4 A once parked, with `chargeStatus` alternating 2 and 3 in step with the sign. That is battery pack current (draw and regen), not DC charging current as the Chinese name suggests. Map it as battery current if at all.

[^twoenc]: Two encodings for the same state. MQTT sent `trunk` 3 and `chargeStatus` 2 or 3, while the REST condition endpoint sent `trunk` 0 and `chargeStatus` 1 at the same moments. Decode the MQTT copy separately from the REST one.

[^seat]: Read 6 in MQTT and 0 from other sources at the same moments (for example a 6, 0, 6 flip within a second at 06:59:44). Seats were not used, so 6 and 0 both look like "off" in different encodings rather than a real change.

[^varies]: Changed (0, 2 and 7), so it does track the fan level. Values seen only; the scale is not decoded.
