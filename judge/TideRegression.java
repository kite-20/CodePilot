import java.util.*;

public final class TideRegression {
    public static void main(String[] args) {
        Object actual0 = Tide.shallow(-4);
        if (!Objects.equals(actual0, true)) {
            throw new AssertionError("Tide case 0: expected " + true + ", got " + actual0);
        }
        Object actual1 = Tide.shallow(0);
        if (!Objects.equals(actual1, true)) {
            throw new AssertionError("Tide case 1: expected " + true + ", got " + actual1);
        }
        Object actual2 = Tide.shallow(14);
        if (!Objects.equals(actual2, true)) {
            throw new AssertionError("Tide case 2: expected " + true + ", got " + actual2);
        }
        Object actual3 = Tide.shallow(15);
        if (!Objects.equals(actual3, false)) {
            throw new AssertionError("Tide case 3: expected " + false + ", got " + actual3);
        }
        Object actual4 = Tide.shallow(16);
        if (!Objects.equals(actual4, false)) {
            throw new AssertionError("Tide case 4: expected " + false + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
