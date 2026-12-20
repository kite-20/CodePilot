import java.util.*;

public final class FestivalRegression {
    public static void main(String[] args) {
        Object actual0 = Festival.finish("30");
        if (!Objects.equals(actual0, 30)) {
            throw new AssertionError("Festival case 0: expected " + 30 + ", got " + actual0);
        }
        Object actual1 = Festival.finish("5,5,5");
        if (!Objects.equals(actual1, 25)) {
            throw new AssertionError("Festival case 1: expected " + 25 + ", got " + actual1);
        }
        Object actual2 = Festival.finish("0,0,0,0");
        if (!Objects.equals(actual2, 15)) {
            throw new AssertionError("Festival case 2: expected " + 15 + ", got " + actual2);
        }
        System.out.println("PASS regression");
    }
}
