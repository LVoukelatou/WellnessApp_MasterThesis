import 'package:flutter/material.dart'; // Για τη δημιουργία του UI
import 'package:health/health.dart';

class HealthService {
  static final health = Health();

  static Future<Map<String, dynamic>> fetchHealthData() async {
    List<HealthDataType> types = [
      HealthDataType.STEPS,
      HealthDataType.HEART_RATE,
      HealthDataType.RESTING_HEART_RATE,
      HealthDataType.SLEEP_SESSION,
      HealthDataType.HEART_RATE_VARIABILITY_RMSSD,
    ];

    // nullable αρχικές τιμές
    int? steps;
    double? hrv;
    double? heartRate;
    double? restingHeartRate;
    double? sleepHours;

    try {
      //Ανάκτηση δεδομένων υγείας από το Health Connect
      await health
          .configure(); // ετοιμάσου να διαβάσεις δεδομένα από το Health Connect
      final status = await health
          .getHealthConnectSdkStatus(); // για debug κοιτάμε εάν είναι εγκατεστημένο το Health Connect στο κινητό; και αν ναι, είναι ενεργοποιημένο;
      debugPrint("STATUS = $status");

      final granted = await health.requestAuthorization(
        types,
      ); //εμφανίζεται το popup στον χρήστη, μπορεί να δώσει και σε ορισμένα μονο δεδομέα άδεια, απλά θα μείνουν null 
      debugPrint("GRANTED = $granted");

      if (!granted) {
        debugPrint("Ο χρήστης δεν έδωσε άδειες... διακοπή");
        return {
          'permissionsGranted': false,
          'steps': null,
          'hrv': null,
          'heartRate': null,
          'restingHeartRate': null,
          'sleepHours': null,
        };
      }

      final endTime = DateTime.now();
      final startTime = endTime.subtract(const Duration(days: 1));

      // Ανάκτηση βημάτων
      try {
        steps = await health.getTotalStepsInInterval(startTime, endTime);
      } catch (e) {
        debugPrint("Σφάλμα ανάκτησης βημάτων: $e");
      }

      // Ανάκτηση HRV
      try {
        final hrvData = await health.getHealthDataFromTypes(
          startTime: startTime,
          endTime: endTime,
          types: [HealthDataType.HEART_RATE_VARIABILITY_RMSSD],
        );
        if (hrvData.isNotEmpty) {
          double sum = 0.0;
          for (var data in hrvData) {
            sum += (data.value as NumericHealthValue).numericValue.toDouble();
          }
          hrv = sum / hrvData.length;
        }
      } catch (e) {
        debugPrint("Σφάλμα ανάκτησης HRV: $e");
      }

      // Ανάκτηση HR
      try {
        final hrData = await health.getHealthDataFromTypes(
          startTime: startTime,
          endTime: endTime,
          types: [HealthDataType.HEART_RATE],
        );
        if (hrData.isNotEmpty) {
          double sum = 0.0;
          for (var data in hrData) {
            sum += (data.value as NumericHealthValue).numericValue.toDouble();
          }
          heartRate = sum / hrData.length;
        }
      } catch (e) {
        debugPrint("Σφάλμα ανάκτησης HR: $e");
      }

      // Ανάκτηση Resting HR
      try {
        final restingHrData = await health.getHealthDataFromTypes(
          startTime: endTime.subtract(const Duration(days: 2)), // 48ωρο στην περίπτωση που το smartwatch δεν έχει καταγράψει resting HR την προηγούμενη μέρα, να πάρουμε την πιο πρόσφατη τιμή
          endTime: endTime,
          types: [HealthDataType.RESTING_HEART_RATE],
        );
      if (restingHrData.isNotEmpty) {
        restingHrData.sort((a, b) => a.dateTo.compareTo(b.dateTo)); // από την παλαιότερη στην πιο πρόσφατη
        restingHeartRate =
        (restingHrData.last.value as NumericHealthValue).numericValue.toDouble(); // η πιο πρόσφατη τιμή
      }
      debugPrint("RESTING HR = $restingHeartRate (εγγραφές: ${restingHrData.length})");
      } catch (e) {
        debugPrint("Σφάλμα ανάκτησης Resting HR: $e");
      }

      // Ανάκτηση δεδομένων ύπνου
      try {
        final sleepData = await health.getHealthDataFromTypes(
          startTime: startTime,
          endTime: endTime,
          types: [HealthDataType.SLEEP_SESSION],
        );
        if (sleepData.isNotEmpty) {
          double totalMinutes = 0.0;
          for (var data in sleepData) {
            totalMinutes += (data.value as NumericHealthValue).numericValue
                .toDouble();
          }
          sleepHours = totalMinutes / 60.0;
        }
      } catch (e) {
        debugPrint("Σφάλμα ανάκτησης ύπνου: $e");
      }
    } catch (e) {
      debugPrint("Σφάλμα κατά την ανάκτηση δεδομένων υγείας: $e");
    }
    // Επιστρέφουμε όλα τα δεδομένα συγκεντρωμένα
    return {
      'permissionsGranted': true,
      'steps': steps,
      'hrv': hrv,
      'heartRate': heartRate,
      'restingHeartRate': restingHeartRate,
      'sleepHours': sleepHours,
    };
  }
}
