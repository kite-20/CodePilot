import java.util.*;

public final class AddressRegression {
    public static void main(String[] args) {
        Object actual0 = Address.label("N:7");
        if (!Objects.equals(actual0, "Invalid")) {
            throw new AssertionError("Address case 0: expected " + "Invalid" + ", got " + actual0);
        }
        Object actual1 = Address.label("N:7:8");
        if (!Objects.equals(actual1, "8")) {
            throw new AssertionError("Address case 1: expected " + "8" + ", got " + actual1);
        }
        Object actual2 = Address.label("N:7:8:9");
        if (!Objects.equals(actual2, "Invalid")) {
            throw new AssertionError("Address case 2: expected " + "Invalid" + ", got " + actual2);
        }
        Object actual3 = Address.label("A:1:");
        if (!Objects.equals(actual3, "Lobby")) {
            throw new AssertionError("Address case 3: expected " + "Lobby" + ", got " + actual3);
        }
        System.out.println("PASS regression");
    }
}
