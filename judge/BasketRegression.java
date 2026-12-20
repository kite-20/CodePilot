import java.util.*;

public final class BasketRegression {
    public static void main(String[] args) {
        Object actual0 = Basket.net(new String[]{"x","y","x"},new int[]{3,1,-3});
        if (!Objects.equals(actual0, Map.of("x",0,"y",1))) {
            throw new AssertionError("Basket case 0: expected " + Map.of("x",0,"y",1) + ", got " + actual0);
        }
        Object actual1 = Basket.net(new String[]{"a"},new int[]{-2});
        if (!Objects.equals(actual1, Map.of("a",-2))) {
            throw new AssertionError("Basket case 1: expected " + Map.of("a",-2) + ", got " + actual1);
        }
        Object actual2 = Basket.net(new String[]{},new int[]{});
        if (!Objects.equals(actual2, Map.of())) {
            throw new AssertionError("Basket case 2: expected " + Map.of() + ", got " + actual2);
        }
        System.out.println("PASS regression");
    }
}
