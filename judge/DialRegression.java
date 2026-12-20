import java.util.*;

public final class DialRegression {
    public static void main(String[] args) {
        Object actual0 = Dial.degrees(0);
        if (!Objects.equals(actual0, 0)) {
            throw new AssertionError("Dial case 0: expected " + 0 + ", got " + actual0);
        }
        Object actual1 = Dial.degrees(1);
        if (!Objects.equals(actual1, 0)) {
            throw new AssertionError("Dial case 1: expected " + 0 + ", got " + actual1);
        }
        Object actual2 = Dial.degrees(24);
        if (!Objects.equals(actual2, 2)) {
            throw new AssertionError("Dial case 2: expected " + 2 + ", got " + actual2);
        }
        Object actual3 = Dial.degrees(35);
        if (!Objects.equals(actual3, 4)) {
            throw new AssertionError("Dial case 3: expected " + 4 + ", got " + actual3);
        }
        Object actual4 = Dial.degrees(99);
        if (!Objects.equals(actual4, 10)) {
            throw new AssertionError("Dial case 4: expected " + 10 + ", got " + actual4);
        }
        Object actual5 = Dial.degrees(10000);
        if (!Objects.equals(actual5, 1000)) {
            throw new AssertionError("Dial case 5: expected " + 1000 + ", got " + actual5);
        }
        System.out.println("PASS regression");
    }
}
