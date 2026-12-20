final class Rainfall {
    static int daily(int[] readings) {
        int sum = 0, count = 0;
        for (int mm : readings) {
            if (mm >= 0) { sum += mm; count++; }
        }
        return count == 0 ? -1 : sum / readings.length;
    }
}
