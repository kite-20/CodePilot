import java.util.*;

public final class NightShowRegression {
    public static void main(String[] args) {
        Object actual0 = NightShow.open(21);
        if (!Objects.equals(actual0, true)) {
            throw new AssertionError("NightShow case 0: expected " + true + ", got " + actual0);
        }
        Object actual1 = NightShow.open(0);
        if (!Objects.equals(actual1, true)) {
            throw new AssertionError("NightShow case 1: expected " + true + ", got " + actual1);
        }
        Object actual2 = NightShow.open(4);
        if (!Objects.equals(actual2, true)) {
            throw new AssertionError("NightShow case 2: expected " + true + ", got " + actual2);
        }
        Object actual3 = NightShow.open(5);
        if (!Objects.equals(actual3, false)) {
            throw new AssertionError("NightShow case 3: expected " + false + ", got " + actual3);
        }
        Object actual4 = NightShow.open(20);
        if (!Objects.equals(actual4, false)) {
            throw new AssertionError("NightShow case 4: expected " + false + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
