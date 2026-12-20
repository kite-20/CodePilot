final class Stage {
    static int runtime(int[] minutes) {
        int sum = java.util.Arrays.stream(minutes).sum();
        return sum + minutes.length * 5;
    }
    static int cleanup(int count) { return count * 5; }
}
